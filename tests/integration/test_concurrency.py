"""Real multi-threaded PostgreSQL concurrency tests (NO SQLite, NO lock mocking)."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import (
    InsufficientStock,
    InvalidReservationState,
    InvalidStockAdjustment,
    ReservationExpired,
)
from app.models.enums import OrderStatus, ReservationStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.reservation import Reservation
from app.schemas.inventory import StockAdjustmentRequest
from app.services.inventory_service import InventoryService
from app.services.reservation_service import ReservationService
from app.utils.datetime_utils import utc_now


def _seed_inventory(session_factory: sessionmaker[Session], *, total_stock: int) -> uuid.UUID:
    session = session_factory()
    try:
        item = Inventory(
            sku=f"CONC-{uuid.uuid4().hex[:12]}",
            name="High Contention Legal Asset",
            category="Equipment",
            total_stock=total_stock,
            reserved_stock=0,
        )
        session.add(item)
        session.commit()
        return item.id
    finally:
        session.close()


def _seed_orders(session_factory: sessionmaker[Session], count: int) -> list[uuid.UUID]:
    session = session_factory()
    try:
        orders = [
            Order(
                order_reference=f"ORD-CONC-{uuid.uuid4().hex[:12]}",
                employee_reference=f"EMP-{idx}",
                status=OrderStatus.PENDING.value,
            )
            for idx in range(count)
        ]
        session.add_all(orders)
        session.commit()
        return [o.id for o in orders]
    finally:
        session.close()


@pytest.mark.concurrency
def test_a_high_contention_100_stock_200_concurrent_requests(
    session_factory: sessionmaker[Session],
) -> None:
    """Test A: 100 units, 200 concurrent qty=1 requests -> 100 succeed, 100 insufficient."""
    inventory_id = _seed_inventory(session_factory, total_stock=100)
    order_ids = _seed_orders(session_factory, 200)
    max_workers = 20

    def reserve_worker(order_id: uuid.UUID) -> str:
        session = session_factory()
        try:
            service = ReservationService(db=session)
            service.create_reservation(
                inventory_id=inventory_id,
                order_id=order_id,
                quantity=1,
                idempotency_key=f"conc-a-{order_id}",
            )
            return "SUCCESS"
        except InsufficientStock:
            return "INSUFFICIENT_STOCK"
        finally:
            session.close()

    results: list[str] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(reserve_worker, oid) for oid in order_ids]
        for future in as_completed(futures):
            results.append(future.result())

    successes = results.count("SUCCESS")
    rejected = results.count("INSUFFICIENT_STOCK")
    assert successes == 100
    assert rejected == 100
    assert len(results) == 200

    verify = session_factory()
    try:
        item = verify.get(Inventory, inventory_id)
        assert item is not None
        assert item.total_stock == 100
        assert item.reserved_stock == 100
        assert item.available_stock == 0
        oversold = max(0, item.reserved_stock - item.total_stock)
        assert oversold == 0
    finally:
        verify.close()


@pytest.mark.concurrency
def test_b_conflicting_quantities_10_stock_7_and_6(
    session_factory: sessionmaker[Session],
) -> None:
    """Test B: Stock 10, concurrent requests for 7 and 6 -> exactly one wins."""
    for _ in range(3):
        inventory_id = _seed_inventory(session_factory, total_stock=10)
        ord_a, ord_b = _seed_orders(session_factory, 2)
        barrier = threading.Barrier(2)

        def worker(
            order_id: uuid.UUID,
            qty: int,
            *,
            inv_id: uuid.UUID = inventory_id,
            sync_barrier: threading.Barrier = barrier,
        ) -> str:
            session = session_factory()
            try:
                sync_barrier.wait(timeout=10)
                service = ReservationService(db=session)
                service.create_reservation(
                    inventory_id=inv_id,
                    order_id=order_id,
                    quantity=qty,
                    idempotency_key=f"conc-b-{order_id}",
                )
                return f"OK:{qty}"
            except InsufficientStock:
                return f"REJECTED:{qty}"
            finally:
                session.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(worker, ord_a, 7)
            f2 = executor.submit(worker, ord_b, 6)
            outcomes = [f1.result(), f2.result()]

        ok_outcomes = [o for o in outcomes if o.startswith("OK:")]
        rejected_outcomes = [o for o in outcomes if o.startswith("REJECTED:")]
        assert len(ok_outcomes) == 1
        assert len(rejected_outcomes) == 1

        verify = session_factory()
        try:
            item = verify.get(Inventory, inventory_id)
            assert item is not None
            assert item.available_stock >= 0
            assert item.reserved_stock in (6, 7)
        finally:
            verify.close()


@pytest.mark.concurrency
def test_c_exact_capacity_50_stock_50_requests(
    session_factory: sessionmaker[Session],
) -> None:
    """Test C: Stock 50, 50 concurrent qty=1 requests -> all 50 succeed."""
    inventory_id = _seed_inventory(session_factory, total_stock=50)
    order_ids = _seed_orders(session_factory, 50)
    barrier = threading.Barrier(10)

    def worker(order_id: uuid.UUID, idx: int) -> bool:
        session = session_factory()
        try:
            if idx < 10:
                barrier.wait(timeout=10)
            service = ReservationService(db=session)
            service.create_reservation(
                inventory_id=inventory_id,
                order_id=order_id,
                quantity=1,
                idempotency_key=f"conc-c-{order_id}",
            )
            return True
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=10) as executor:
        outcomes = list(executor.map(lambda pair: worker(pair[1], pair[0]), enumerate(order_ids)))

    assert all(outcomes)
    assert len(outcomes) == 50

    verify = session_factory()
    try:
        item = verify.get(Inventory, inventory_id)
        assert item is not None
        assert item.reserved_stock == 50
        assert item.available_stock == 0
    finally:
        verify.close()


@pytest.mark.concurrency
def test_d_concurrent_duplicate_idempotency_key(
    session_factory: sessionmaker[Session],
) -> None:
    """Test D: Simultaneous requests with same Idempotency-Key create only 1 reservation."""
    inventory_id = _seed_inventory(session_factory, total_stock=20)
    (order_id,) = _seed_orders(session_factory, 1)
    shared_key = f"conc-d-{uuid.uuid4().hex}"
    workers = 8
    barrier = threading.Barrier(workers)

    def worker(_: int) -> uuid.UUID:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            service = ReservationService(db=session)
            res, _is_replay = service.create_reservation(
                inventory_id=inventory_id,
                order_id=order_id,
                quantity=4,
                idempotency_key=shared_key,
            )
            return res.id
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=workers) as executor:
        reservation_ids = list(executor.map(worker, range(workers)))

    assert len(set(reservation_ids)) == 1

    verify = session_factory()
    try:
        item = verify.get(Inventory, inventory_id)
        assert item is not None
        assert item.reserved_stock == 4
        assert item.available_stock == 16
        assert verify.query(Reservation).filter_by(order_id=order_id).count() == 1
    finally:
        verify.close()


@pytest.mark.concurrency
def test_e_concurrent_confirmation_and_expiration(
    session_factory: sessionmaker[Session],
) -> None:
    """Test E: Confirm vs expire race results in exactly one valid terminal state."""
    inventory_id = _seed_inventory(session_factory, total_stock=10)
    (order_id,) = _seed_orders(session_factory, 1)

    setup = session_factory()
    try:
        service = ReservationService(db=setup)
        res, _ = service.create_reservation(
            inventory_id=inventory_id,
            order_id=order_id,
            quantity=4,
            idempotency_key=f"conc-e-{uuid.uuid4().hex}",
        )
        res_id = res.id
        # Set deadline to now so expire worker considers it overdue and confirm races against it.
        row = setup.get(Reservation, res_id)
        assert row is not None
        row.expires_at = utc_now() - timedelta(seconds=1)
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def confirm_worker() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            # Confirm slightly before deadline or at real wall clock (which may observe expiry).
            ReservationService(db=session).confirm_reservation(res_id)
            return "CONFIRMED"
        except (ReservationExpired, InvalidReservationState):
            return "EXPIRED_REJECTED"
        finally:
            session.close()

    def expire_worker() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            released = ReservationService(db=session).expire_reservation_by_id(res_id)
            return "EXPIRED" if released else "NOOP"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        c_future = executor.submit(confirm_worker)
        e_future = executor.submit(expire_worker)
        c_result, e_result = c_future.result(), e_future.result()

    assert c_result in {"CONFIRMED", "EXPIRED_REJECTED"}
    assert e_result in {"EXPIRED", "NOOP"}

    verify = session_factory()
    try:
        item = verify.get(Inventory, inventory_id)
        order = verify.get(Order, order_id)
        res = verify.get(Reservation, res_id)
        assert item is not None and order is not None and res is not None
        assert item.reserved_stock == 0
        assert res.status == order.status
        assert res.status in {ReservationStatus.CONFIRMED.value, ReservationStatus.EXPIRED.value}
        if res.status == ReservationStatus.CONFIRMED.value:
            assert item.total_stock == 6
        else:
            assert item.total_stock == 10
    finally:
        verify.close()


@pytest.mark.concurrency
def test_f_concurrent_cancellation_and_expiration(
    session_factory: sessionmaker[Session],
) -> None:
    """Test F: Cancel vs expire race releases stock exactly once."""
    inventory_id = _seed_inventory(session_factory, total_stock=10)
    (order_id,) = _seed_orders(session_factory, 1)

    setup = session_factory()
    try:
        res, _ = ReservationService(db=setup).create_reservation(
            inventory_id=inventory_id,
            order_id=order_id,
            quantity=5,
            idempotency_key=f"conc-f-{uuid.uuid4().hex}",
        )
        res_id = res.id
        # Set deadline slightly in the past so cancel and expire both contend for stock release.
        row = setup.get(Reservation, res_id)
        assert row is not None
        row.expires_at = utc_now() - timedelta(seconds=1)
        setup.commit()
    finally:
        setup.close()

    barrier = threading.Barrier(2)

    def cancel_worker() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            ReservationService(db=session).cancel_reservation(res_id)
            return "CANCELLED"
        except (ReservationExpired, InvalidReservationState):
            return "EXPIRED_REJECTED"
        finally:
            session.close()

    def expire_worker() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            released = ReservationService(db=session).expire_reservation_by_id(res_id)
            return "EXPIRED" if released else "NOOP"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(cancel_worker)
        f2 = executor.submit(expire_worker)
        _ = f1.result(), f2.result()

    verify = session_factory()
    try:
        item = verify.get(Inventory, inventory_id)
        order = verify.get(Order, order_id)
        res = verify.get(Reservation, res_id)
        assert item is not None and order is not None and res is not None
        assert item.total_stock == 10
        assert item.reserved_stock == 0
        assert res.status == order.status
        assert res.status in {ReservationStatus.CANCELLED.value, ReservationStatus.EXPIRED.value}
    finally:
        verify.close()


@pytest.mark.concurrency
def test_g_concurrent_stock_adjustment_and_reservation(
    session_factory: sessionmaker[Session],
) -> None:
    """Test G: Stock reduction cannot violate reserved_stock <= total_stock under contention."""
    inventory_id = _seed_inventory(session_factory, total_stock=10)
    (order_id,) = _seed_orders(session_factory, 1)
    barrier = threading.Barrier(2)

    def reserve_worker() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            ReservationService(db=session).create_reservation(
                inventory_id=inventory_id,
                order_id=order_id,
                quantity=7,
                idempotency_key=f"conc-g-{order_id}",
            )
            return "RESERVED"
        except InsufficientStock:
            return "INSUFFICIENT"
        finally:
            session.close()

    def adjust_worker() -> str:
        session = session_factory()
        try:
            barrier.wait(timeout=10)
            InventoryService(db=session).adjust_stock(
                inventory_id,
                StockAdjustmentRequest(total_stock=5),
            )
            return "ADJUSTED"
        except InvalidStockAdjustment:
            return "REJECTED"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        r_future = executor.submit(reserve_worker)
        a_future = executor.submit(adjust_worker)
        r_res, a_res = r_future.result(), a_future.result()

    # Both cannot succeed because reserved=7 > adjusted total=5.
    assert not (r_res == "RESERVED" and a_res == "ADJUSTED")

    verify = session_factory()
    try:
        item = verify.get(Inventory, inventory_id)
        assert item is not None
        assert item.reserved_stock <= item.total_stock
        assert item.available_stock >= 0
    finally:
        verify.close()
