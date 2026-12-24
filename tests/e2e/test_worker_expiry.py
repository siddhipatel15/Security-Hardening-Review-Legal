"""End-to-end test verifying Redis + Celery worker automatically expires reservations."""

from __future__ import annotations

import os
import time
import uuid
from datetime import timedelta

import pytest
import redis
from sqlalchemy.orm import sessionmaker

from app.models.enums import OrderStatus, ReservationStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.reservation import Reservation
from app.services.reservation_service import ReservationService
from app.utils.datetime_utils import utc_now


@pytest.mark.e2e
def test_celery_worker_releases_expired_reservation_end_to_end(
    session_factory: sessionmaker,
) -> None:
    """Requires live PostgreSQL, Redis, Celery worker, and Celery Beat.

    Enqueues `release_expired_reservations` via the real Redis broker and waits
    for the running Celery worker to reclaim stock in PostgreSQL.
    """
    redis_url = os.getenv("CELERY_BROKER_URL", os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    try:
        r = redis.Redis.from_url(redis_url, socket_connect_timeout=2)
        r.ping()
        r.close()
    except Exception as exc:
        pytest.fail(f"Redis broker unavailable for e2e worker test ({redis_url}): {exc}")

    setup = session_factory()
    try:
        item = Inventory(
            sku=f"E2E-{uuid.uuid4().hex[:10]}",
            name="E2E Worker Asset",
            category="Stationery",
            total_stock=10,
            reserved_stock=0,
        )
        order = Order(
            order_reference=f"ORD-E2E-{uuid.uuid4().hex[:10]}",
            employee_reference="EMP-E2E",
            status=OrderStatus.PENDING.value,
        )
        setup.add_all([item, order])
        setup.commit()

        res, _ = ReservationService(db=setup).create_reservation(
            inventory_id=item.id,
            order_id=order.id,
            quantity=4,
            idempotency_key=f"e2e-{uuid.uuid4().hex}",
        )
        row = setup.get(Reservation, res.id)
        assert row is not None
        row.expires_at = utc_now() - timedelta(seconds=10)
        setup.commit()
        inv_id, ord_id, res_id = item.id, order.id, res.id
    finally:
        setup.close()

    from app.workers.celery_app import celery_app

    celery_app.send_task("release_expired_reservations")

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        check = session_factory()
        try:
            refreshed = check.get(Reservation, res_id)
            if refreshed is not None and refreshed.status == ReservationStatus.EXPIRED.value:
                break
        finally:
            check.close()
        time.sleep(0.5)

    verify = session_factory()
    try:
        inv_final = verify.get(Inventory, inv_id)
        ord_final = verify.get(Order, ord_id)
        res_final = verify.get(Reservation, res_id)
        assert inv_final is not None and ord_final is not None and res_final is not None
        assert res_final.status == ReservationStatus.EXPIRED.value
        assert ord_final.status == OrderStatus.EXPIRED.value
        assert inv_final.reserved_stock == 0
        assert inv_final.available_stock == 10
    finally:
        verify.close()
