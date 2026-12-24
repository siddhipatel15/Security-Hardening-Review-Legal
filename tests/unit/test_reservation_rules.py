"""Unit tests for domain exceptions, retry classification, and lifecycle enums."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import OperationalError

from app.core.exceptions import (
    DatabaseUnavailable,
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
from app.models.enums import TERMINAL_RESERVATION_STATUSES, ReservationStatus
from app.services.reservation_service import is_retryable_db_error


@pytest.mark.unit
def test_domain_exceptions_define_stable_codes_and_statuses() -> None:
    cases = [
        (InventoryNotFound(), 404, "INVENTORY_NOT_FOUND"),
        (OrderNotFound(), 404, "ORDER_NOT_FOUND"),
        (ReservationNotFound(), 404, "RESERVATION_NOT_FOUND"),
        (InsufficientStock(), 409, "INSUFFICIENT_STOCK"),
        (InvalidQuantity(), 400, "INVALID_QUANTITY"),
        (InvalidReservationState(), 409, "INVALID_RESERVATION_STATE"),
        (ReservationExpired(), 409, "RESERVATION_EXPIRED"),
        (DuplicateOrder(), 409, "DUPLICATE_ORDER"),
        (IdempotencyConflict(), 409, "IDEMPOTENCY_CONFLICT"),
        (DatabaseUnavailable(), 503, "DATABASE_UNAVAILABLE"),
    ]
    for exc, status_code, code in cases:
        assert exc.status_code == status_code
        assert exc.code == code
        assert exc.message_key


@pytest.mark.unit
def test_terminal_reservation_statuses() -> None:
    assert ReservationStatus.ACTIVE not in TERMINAL_RESERVATION_STATUSES
    assert {
        ReservationStatus.CONFIRMED,
        ReservationStatus.CANCELLED,
        ReservationStatus.EXPIRED,
    } == TERMINAL_RESERVATION_STATUSES


@pytest.mark.unit
@pytest.mark.parametrize(
    ("sqlstate", "expected"),
    [
        ("40P01", True),
        ("40001", True),
        ("23505", False),
        ("08006", False),
        (None, False),
    ],
)
def test_is_retryable_db_error(sqlstate: str | None, expected: bool) -> None:
    class FakeOrig(Exception):
        pass

    orig = FakeOrig("db error")
    orig.sqlstate = sqlstate  # type: ignore[attr-defined]
    exc = OperationalError("SELECT 1", {}, orig)
    assert is_retryable_db_error(exc) is expected
