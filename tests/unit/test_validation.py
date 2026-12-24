"""Unit tests for request schemas, hashing, settings, and datetime helpers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.inventory import InventoryCreate, InventoryUpdate, StockAdjustmentRequest
from app.schemas.order import OrderCreate
from app.schemas.reservation import ReservationCreate
from app.services.reservation_service import compute_request_hash
from app.utils.datetime_utils import add_seconds, ensure_utc, utc_now


@pytest.mark.unit
def test_inventory_create_rejects_negative_stock() -> None:
    with pytest.raises(ValidationError):
        InventoryCreate(sku="LEG-1", name="Folder", category="Stationery", total_stock=-1)


@pytest.mark.unit
def test_inventory_create_strips_blank_fields() -> None:
    with pytest.raises(ValidationError):
        InventoryCreate(sku="   ", name="Folder", category="Stationery", total_stock=5)

    item = InventoryCreate(
        sku="  LEG-10  ",
        name="  Binder  ",
        category="  Filing  ",
        total_stock=10,
    )
    assert item.sku == "LEG-10"
    assert item.name == "Binder"
    assert item.category == "Filing"


@pytest.mark.unit
def test_inventory_update_rejects_blank_name() -> None:
    with pytest.raises(ValidationError):
        InventoryUpdate(name="   ")


@pytest.mark.unit
def test_stock_adjustment_requires_exactly_one_mode() -> None:
    with pytest.raises(ValidationError):
        StockAdjustmentRequest()
    with pytest.raises(ValidationError):
        StockAdjustmentRequest(delta=5, total_stock=50)

    assert StockAdjustmentRequest(delta=-3).delta == -3
    assert StockAdjustmentRequest(total_stock=20).total_stock == 20


@pytest.mark.unit
def test_order_create_strips_and_validates() -> None:
    order = OrderCreate(order_reference=" ORD-1 ", employee_reference=" EMP-1 ")
    assert order.order_reference == "ORD-1"
    assert order.employee_reference == "EMP-1"

    with pytest.raises(ValidationError):
        OrderCreate(order_reference="", employee_reference="EMP-1")


@pytest.mark.unit
@pytest.mark.parametrize("qty", [0, -1, -100])
def test_reservation_create_rejects_non_positive_quantity(qty: int) -> None:
    with pytest.raises(ValidationError):
        ReservationCreate(
            order_id=uuid.uuid4(),
            inventory_id=uuid.uuid4(),
            quantity=qty,
        )


@pytest.mark.unit
def test_compute_request_hash_is_deterministic_and_payload_sensitive() -> None:
    inv_id = uuid.uuid4()
    ord_id = uuid.uuid4()
    h1 = compute_request_hash(inv_id, ord_id, 5)
    h2 = compute_request_hash(inv_id, ord_id, 5)
    h3 = compute_request_hash(inv_id, ord_id, 6)
    h4 = compute_request_hash(uuid.uuid4(), ord_id, 5)

    assert h1 == h2
    assert h1 != h3
    assert h1 != h4
    assert len(h1) == 64


@pytest.mark.unit
def test_datetime_utils_produce_aware_utc() -> None:
    now = utc_now()
    assert now.tzinfo == UTC

    naive = datetime(2026, 12, 22, 10, 0, 0)
    aware = ensure_utc(naive)
    assert aware.tzinfo == UTC

    shifted = add_seconds(naive, 900)
    assert shifted == datetime(2026, 12, 22, 10, 15, 0, tzinfo=UTC)


@pytest.mark.unit
def test_settings_validates_log_level_and_languages() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://u:p@localhost:5432/db",
        log_level="debug",
        supported_languages="en, hi, gu",
    )
    assert settings.log_level == "DEBUG"
    assert settings.supported_languages_list == ["en", "hi", "gu"]

    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            log_level="VERBOSE",
        )
