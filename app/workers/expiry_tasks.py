"""Periodic Celery task releasing expired inventory reservations safely."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.logging import get_logger
from app.services.reservation_service import ReservationService
from app.utils.datetime_utils import ensure_utc, utc_now
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


def process_expired_reservations_batch(
    *,
    session_factory: sessionmaker[Session] | None = None,
    batch_size: int | None = None,
    now: datetime | None = None,
    max_retries: int | None = None,
    retry_base_delay_seconds: float | None = None,
) -> dict[str, int]:
    """Scan and idempotently release overdue ACTIVE reservations.

    Uses a non-locking candidate ID query followed by an isolated session and
    transaction per reservation, preserving canonical lock ordering
    (Inventory -> Order -> Reservation).
    """
    settings = get_settings()
    factory = session_factory or get_session_factory()
    effective_batch_size = batch_size if batch_size is not None else settings.expiry_batch_size
    effective_retries = max_retries if max_retries is not None else settings.max_lock_retries
    effective_delay = (
        retry_base_delay_seconds
        if retry_base_delay_seconds is not None
        else settings.retry_base_delay_seconds
    )
    reference_time = ensure_utc(now) if now is not None else utc_now()

    candidate_ids: list[uuid.UUID] = []
    scan_session = factory()
    try:
        scan_service = ReservationService(
            db=scan_session,
            ttl_seconds=settings.reservation_ttl_seconds,
            max_retries=effective_retries,
            retry_base_delay_seconds=effective_delay,
        )
        candidate_ids = scan_service.list_expired_candidate_ids(
            limit=effective_batch_size,
            now=reference_time,
        )
    finally:
        scan_session.close()

    processed_count = len(candidate_ids)
    released_count = 0
    failed_count = 0

    for reservation_id in candidate_ids:
        item_session = factory()
        try:
            service = ReservationService(
                db=item_session,
                ttl_seconds=settings.reservation_ttl_seconds,
                max_retries=effective_retries,
                retry_base_delay_seconds=effective_delay,
            )
            released = service.expire_reservation_by_id(
                reservation_id,
                now=reference_time,
            )
            if released:
                released_count += 1
        except Exception as exc:
            item_session.rollback()
            failed_count += 1
            logger.error(
                "Failed to expire reservation candidate",
                extra={
                    "operation": "release_expired_reservations",
                    "reservation_id": reservation_id,
                    "outcome": "failed",
                    "error_code": type(exc).__name__,
                },
                exc_info=exc,
            )
        finally:
            item_session.close()

    logger.info(
        "Expired reservation scan completed",
        extra={
            "operation": "release_expired_reservations",
            "outcome": "completed",
            "processed_count": processed_count,
            "released_count": released_count,
            "failed_count": failed_count,
        },
    )
    return {
        "processed_count": processed_count,
        "released_count": released_count,
        "failed_count": failed_count,
    }


@celery_app.task(
    name="release_expired_reservations",
    bind=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=3,
)
def release_expired_reservations(self: Any) -> dict[str, int]:
    """Celery Beat periodic entry point for releasing expired reservations."""
    return process_expired_reservations_batch()
