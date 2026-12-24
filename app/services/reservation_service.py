"""Concurrency-safe inventory reservation engine using PostgreSQL row-level locking.

Canonical lock acquisition order across ALL operations:
    1. Inventory   (SELECT ... FOR UPDATE)
    2. Order       (SELECT ... FOR UPDATE)
    3. Reservation (SELECT ... FOR UPDATE)
"""

from __future__ import annotations

import hashlib
import json
import random
import time
import uuid
from datetime import datetime

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    DuplicateOrder,
    IdempotencyConflict,
    InsufficientStock,
    InvalidQuantity,
    InvalidReservationState,
    InventoryNotFound,
    OrderNotFound,
    ReservationExpired,
    ReservationNotFound,
)
from app.core.logging import get_logger
from app.models.enums import OrderStatus, ReservationStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.reservation import Reservation
from app.repositories.inventory_repository import InventoryRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.reservation_repository import ReservationRepository
from app.utils.datetime_utils import add_seconds, ensure_utc, utc_now

logger = get_logger(__name__)

_RETRYABLE_PG_SQLSTATES = frozenset({"40P01", "40001"})


def compute_request_hash(inventory_id: uuid.UUID, order_id: uuid.UUID, quantity: int) -> str:
    """Compute a stable SHA-256 fingerprint for idempotency payload verification."""
    canonical = json.dumps(
        {
            "inventory_id": str(inventory_id),
            "order_id": str(order_id),
            "quantity": int(quantity),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_retryable_db_error(exc: OperationalError) -> bool:
    """Return True for transient PostgreSQL deadlock or serialization errors."""
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return sqlstate in _RETRYABLE_PG_SQLSTATES


class ReservationService:
    """Implements reservation creation, confirmation, cancellation, and expiry."""

    def __init__(
        self,
        db: Session,
        ttl_seconds: int = 900,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 0.05,
    ) -> None:
        self.db = db
        self.ttl_seconds = ttl_seconds
        self.max_retries = max_retries
        self.retry_base_delay_seconds = retry_base_delay_seconds
        self.inventory_repo = InventoryRepository(db)
        self.order_repo = OrderRepository(db)
        self.reservation_repo = ReservationRepository(db)

    def _backoff_sleep(self, attempt: int) -> None:
        delay = self.retry_base_delay_seconds * (2**attempt) + random.uniform(0.0, 0.025)
        time.sleep(delay)

    def _lock_inventory_and_order(
        self,
        inventory_id: uuid.UUID,
        order_id: uuid.UUID,
    ) -> tuple[Inventory, Order]:
        """Acquire locks in canonical order: Inventory -> Order."""
        inventory = self.inventory_repo.get_by_id_for_update(inventory_id)
        if inventory is None:
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

        order = self.order_repo.get_by_id_for_update(order_id)
        if order is None:
            raise OrderNotFound(details={"order_id": str(order_id)})

        return inventory, order

    def _validate_idempotency_replay(
        self,
        existing: Reservation,
        *,
        request_hash: str,
        idempotency_key: str,
    ) -> Reservation:
        if existing.request_hash != request_hash:
            raise IdempotencyConflict(details={"idempotency_key": idempotency_key})
        return existing

    def _expire_locked_records(
        self,
        *,
        inventory: Inventory,
        order: Order,
        reservation: Reservation,
        now: datetime,
    ) -> None:
        """Apply expiration transitions on already-locked records inside caller's txn."""
        inventory.reserved_stock -= reservation.quantity
        inventory.updated_at = now
        reservation.status = ReservationStatus.EXPIRED.value
        reservation.expired_at = now
        reservation.updated_at = now
        order.status = OrderStatus.EXPIRED.value
        order.updated_at = now

    def get_reservation(self, reservation_id: uuid.UUID) -> Reservation:
        reservation = self.reservation_repo.get_by_id(reservation_id)
        if reservation is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        return reservation

    def list_reservations(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        inventory_id: uuid.UUID | None = None,
        order_id: uuid.UUID | None = None,
        owner_user_id: uuid.UUID | None = None,
    ) -> tuple[list[Reservation], int]:
        return self.reservation_repo.list_reservations(
            page=page,
            page_size=page_size,
            status=status,
            inventory_id=inventory_id,
            order_id=order_id,
            owner_user_id=owner_user_id,
        )

    def list_expired_candidate_ids(
        self,
        *,
        limit: int,
        now: datetime | None = None,
    ) -> list[uuid.UUID]:
        reference_time = ensure_utc(now) if now is not None else utc_now()
        return self.reservation_repo.find_expired_candidate_ids(
            now=reference_time,
            limit=limit,
        )

    def create_reservation(
        self,
        *,
        inventory_id: uuid.UUID,
        order_id: uuid.UUID,
        quantity: int,
        idempotency_key: str,
        owner_user_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[Reservation, bool]:
        """Reserve inventory atomically. Returns (reservation, is_idempotent_replay)."""
        if quantity <= 0:
            raise InvalidQuantity(details={"requested_quantity": quantity})

        cleaned_key = idempotency_key.strip()
        if not cleaned_key:
            raise InvalidQuantity(
                code="MISSING_IDEMPOTENCY_KEY",
                message_key="idempotency.missing_key",
                status_code=422,
            )

        request_hash = compute_request_hash(inventory_id, order_id, quantity)

        for attempt in range(self.max_retries + 1):
            try:
                return self._create_reservation_once(
                    inventory_id=inventory_id,
                    order_id=order_id,
                    quantity=quantity,
                    idempotency_key=cleaned_key,
                    owner_user_id=owner_user_id,
                    request_hash=request_hash,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    logger.warning(
                        "Retryable DB error during reservation creation",
                        extra={
                            "operation": "create_reservation",
                            "inventory_id": inventory_id,
                            "order_id": order_id,
                            "attempt": attempt + 1,
                            "outcome": "retrying",
                        },
                    )
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _create_reservation_once(
        self,
        *,
        inventory_id: uuid.UUID,
        order_id: uuid.UUID,
        quantity: int,
        idempotency_key: str,
        owner_user_id: uuid.UUID | None,
        request_hash: str,
        now: datetime,
    ) -> tuple[Reservation, bool]:
        try:
            # Fast non-locking idempotency check scoped strictly to owner_user_id (LEX-002).
            existing_by_key = self.reservation_repo.get_by_idempotency_key(
                idempotency_key,
                owner_user_id=owner_user_id,
            )
            if existing_by_key is not None:
                replay = self._validate_idempotency_replay(
                    existing_by_key,
                    request_hash=request_hash,
                    idempotency_key=idempotency_key,
                )
                self.db.commit()
                return replay, True

            # Acquire locks in canonical order: Inventory -> Order.
            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)

            # Re-check owner-scoped idempotency key and existing order reservation under locks.
            existing_by_key = self.reservation_repo.get_by_idempotency_key(
                idempotency_key,
                owner_user_id=owner_user_id,
            )
            if existing_by_key is not None:
                replay = self._validate_idempotency_replay(
                    existing_by_key,
                    request_hash=request_hash,
                    idempotency_key=idempotency_key,
                )
                self.db.commit()
                return replay, True

            existing_by_order = self.reservation_repo.get_by_order_id(order_id)
            if existing_by_order is not None:
                raise DuplicateOrder(details={"order_id": str(order_id)})

            if order.status != OrderStatus.PENDING.value:
                raise InvalidReservationState(
                    params={"current_status": order.status, "action": "reserve"},
                    details={"order_id": str(order_id), "order_status": order.status},
                )

            available_stock = inventory.total_stock - inventory.reserved_stock
            if quantity > available_stock:
                self.db.rollback()
                logger.warning(
                    "Insufficient stock rejection",
                    extra={
                        "operation": "create_reservation",
                        "inventory_id": inventory_id,
                        "order_id": order_id,
                        "outcome": "rejected",
                        "error_code": "INSUFFICIENT_STOCK",
                    },
                )
                raise InsufficientStock(
                    params={
                        "requested_quantity": quantity,
                        "available_quantity": available_stock,
                    },
                    details={
                        "requested_quantity": quantity,
                        "available_quantity": available_stock,
                    },
                )

            inventory.reserved_stock += quantity
            inventory.updated_at = now

            reservation = Reservation(
                order_id=order.id,
                inventory_id=inventory.id,
                owner_user_id=owner_user_id if owner_user_id is not None else order.owner_user_id,
                quantity=quantity,
                status=ReservationStatus.ACTIVE.value,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                expires_at=add_seconds(now, self.ttl_seconds),
            )
            self.reservation_repo.add(reservation)

            order.status = OrderStatus.RESERVED.value
            order.updated_at = now

            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            # Concurrent race may have inserted the same (owner_user_id, idempotency_key).
            existing_by_key = self.reservation_repo.get_by_idempotency_key(
                idempotency_key,
                owner_user_id=owner_user_id,
            )
            if existing_by_key is not None:
                replay = self._validate_idempotency_replay(
                    existing_by_key,
                    request_hash=request_hash,
                    idempotency_key=idempotency_key,
                )
                return replay, True

            existing_by_order = self.reservation_repo.get_by_order_id(order_id)
            if existing_by_order is not None:
                raise DuplicateOrder(details={"order_id": str(order_id)}) from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        logger.info(
            "Reservation created",
            extra={
                "operation": "create_reservation",
                "inventory_id": inventory.id,
                "order_id": order.id,
                "reservation_id": reservation.id,
                "outcome": "created",
            },
        )
        return reservation, False

    def confirm_reservation(
        self,
        reservation_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> tuple[Reservation, bool]:
        """Confirm an active unexpired reservation. Returns (reservation, is_replay)."""
        for attempt in range(self.max_retries + 1):
            try:
                return self._confirm_reservation_once(
                    reservation_id=reservation_id,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _confirm_reservation_once(
        self,
        *,
        reservation_id: uuid.UUID,
        now: datetime,
    ) -> tuple[Reservation, bool]:
        identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
        if identifiers is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        inventory_id, order_id = identifiers

        expired_now = False
        try:
            # Canonical lock order: Inventory -> Order -> Reservation
            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
            reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
            if reservation is None:
                raise ReservationNotFound(details={"reservation_id": str(reservation_id)})

            if reservation.status == ReservationStatus.CONFIRMED.value:
                self.db.commit()
                return reservation, True

            if reservation.status == ReservationStatus.EXPIRED.value:
                self.db.rollback()
                raise ReservationExpired(details={"reservation_id": str(reservation_id)})

            if reservation.status != ReservationStatus.ACTIVE.value:
                current_status = reservation.status
                self.db.rollback()
                raise InvalidReservationState(
                    params={"current_status": current_status, "action": "confirm"},
                    details={
                        "reservation_id": str(reservation_id),
                        "current_status": current_status,
                    },
                )

            if ensure_utc(reservation.expires_at) <= now:
                # Commit stock release immediately before returning expiration error.
                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=now,
                )
                self.db.commit()
                expired_now = True
            else:
                inventory.total_stock -= reservation.quantity
                inventory.reserved_stock -= reservation.quantity
                inventory.updated_at = now
                reservation.status = ReservationStatus.CONFIRMED.value
                reservation.confirmed_at = now
                reservation.updated_at = now
                order.status = OrderStatus.CONFIRMED.value
                order.updated_at = now
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        if expired_now:
            logger.info(
                "Reservation expired during confirm attempt",
                extra={
                    "operation": "confirm_reservation",
                    "inventory_id": inventory_id,
                    "order_id": order_id,
                    "reservation_id": reservation_id,
                    "outcome": "expired",
                    "error_code": "RESERVATION_EXPIRED",
                },
            )
            raise ReservationExpired(details={"reservation_id": str(reservation_id)})

        logger.info(
            "Reservation confirmed",
            extra={
                "operation": "confirm_reservation",
                "inventory_id": inventory.id,
                "order_id": order.id,
                "reservation_id": reservation.id,
                "outcome": "confirmed",
            },
        )
        return reservation, False

    def cancel_reservation(
        self,
        reservation_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> tuple[Reservation, bool]:
        """Cancel an active unexpired reservation. Returns (reservation, is_replay)."""
        for attempt in range(self.max_retries + 1):
            try:
                return self._cancel_reservation_once(
                    reservation_id=reservation_id,
                    now=ensure_utc(now) if now is not None else utc_now(),
                )
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop termination")  # pragma: no cover

    def _cancel_reservation_once(
        self,
        *,
        reservation_id: uuid.UUID,
        now: datetime,
    ) -> tuple[Reservation, bool]:
        identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
        if identifiers is None:
            raise ReservationNotFound(details={"reservation_id": str(reservation_id)})
        inventory_id, order_id = identifiers

        expired_now = False
        try:
            # Canonical lock order: Inventory -> Order -> Reservation
            inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
            reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
            if reservation is None:
                raise ReservationNotFound(details={"reservation_id": str(reservation_id)})

            if reservation.status == ReservationStatus.CANCELLED.value:
                self.db.commit()
                return reservation, True

            if reservation.status == ReservationStatus.EXPIRED.value:
                self.db.rollback()
                raise ReservationExpired(details={"reservation_id": str(reservation_id)})

            if reservation.status != ReservationStatus.ACTIVE.value:
                current_status = reservation.status
                self.db.rollback()
                raise InvalidReservationState(
                    params={"current_status": current_status, "action": "cancel"},
                    details={
                        "reservation_id": str(reservation_id),
                        "current_status": current_status,
                    },
                )

            if ensure_utc(reservation.expires_at) <= now:
                # Commit expiration stock release before returning error response.
                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=now,
                )
                self.db.commit()
                expired_now = True
            else:
                inventory.reserved_stock -= reservation.quantity
                inventory.updated_at = now
                reservation.status = ReservationStatus.CANCELLED.value
                reservation.cancelled_at = now
                reservation.updated_at = now
                order.status = OrderStatus.CANCELLED.value
                order.updated_at = now
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        if expired_now:
            logger.info(
                "Reservation expired during cancel attempt",
                extra={
                    "operation": "cancel_reservation",
                    "inventory_id": inventory_id,
                    "order_id": order_id,
                    "reservation_id": reservation_id,
                    "outcome": "expired",
                    "error_code": "RESERVATION_EXPIRED",
                },
            )
            raise ReservationExpired(details={"reservation_id": str(reservation_id)})

        logger.info(
            "Reservation cancelled",
            extra={
                "operation": "cancel_reservation",
                "inventory_id": inventory.id,
                "order_id": order.id,
                "reservation_id": reservation.id,
                "outcome": "cancelled",
            },
        )
        return reservation, False

    def expire_reservation_by_id(
        self,
        reservation_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Idempotently expire a single overdue ACTIVE reservation.

        Returns True if stock was released by this call, False if already terminal
        or not yet expired.
        """
        reference_time = ensure_utc(now) if now is not None else utc_now()

        for attempt in range(self.max_retries + 1):
            try:
                identifiers = self.reservation_repo.get_identifiers_by_id(reservation_id)
                if identifiers is None:
                    return False
                inventory_id, order_id = identifiers

                # Canonical lock order: Inventory -> Order -> Reservation
                inventory, order = self._lock_inventory_and_order(inventory_id, order_id)
                reservation = self.reservation_repo.get_by_id_for_update(reservation_id)
                if reservation is None:
                    self.db.rollback()
                    return False

                if (
                    reservation.status != ReservationStatus.ACTIVE.value
                    or ensure_utc(reservation.expires_at) > reference_time
                ):
                    self.db.rollback()
                    return False

                self._expire_locked_records(
                    inventory=inventory,
                    order=order,
                    reservation=reservation,
                    now=reference_time,
                )
                self.db.commit()

                logger.info(
                    "Reservation expired and stock released",
                    extra={
                        "operation": "expire_reservation",
                        "inventory_id": inventory.id,
                        "order_id": order.id,
                        "reservation_id": reservation.id,
                        "outcome": "expired",
                    },
                )
                return True
            except OperationalError as exc:
                self.db.rollback()
                if is_retryable_db_error(exc) and attempt < self.max_retries:
                    self._backoff_sleep(attempt)
                    continue
                raise
            except Exception:
                self.db.rollback()
                raise

        return False  # pragma: no cover
