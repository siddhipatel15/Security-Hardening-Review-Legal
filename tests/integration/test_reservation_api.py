"""Integration tests for reservation lifecycle API endpoints."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.reservation import Reservation
from app.utils.datetime_utils import utc_now


def _create_inventory_and_order(
    client: TestClient,
    *,
    sku: str,
    total_stock: int,
    order_ref: str,
) -> tuple[dict, dict]:
    inv = client.post(
        "/api/v1/inventory",
        json={
            "sku": sku,
            "name": f"Item {sku}",
            "category": "Legal Supplies",
            "total_stock": total_stock,
        },
    ).json()["data"]
    order = client.post(
        "/api/v1/orders",
        json={"order_reference": order_ref, "employee_reference": "EMP-1"},
    ).json()["data"]
    return inv, order


@pytest.mark.integration
def test_health_endpoint_returns_alive(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["code"] == "SERVICE_ALIVE"


@pytest.mark.integration
def test_reservation_create_exact_stock_and_confirm(client: TestClient) -> None:
    inv, order = _create_inventory_and_order(
        client, sku="LEG-RES-1", total_stock=10, order_ref="ORD-RES-1"
    )
    res = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-res-1"},
        json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": 10},
    )
    assert res.status_code == 201
    res_data = res.json()["data"]
    assert res_data["status"] == "ACTIVE"
    assert res_data["reservation_id"] == res_data["id"]

    inv_after = client.get(f"/api/v1/inventory/{inv['id']}").json()["data"]
    assert inv_after["reserved_stock"] == 10
    assert inv_after["available_stock"] == 0

    ord_after = client.get(f"/api/v1/orders/{order['id']}").json()["data"]
    assert ord_after["status"] == "RESERVED"

    confirm = client.post(f"/api/v1/reservations/{res_data['id']}/confirm")
    assert confirm.status_code == 200
    assert confirm.json()["code"] == "RESERVATION_CONFIRMED"
    assert confirm.json()["data"]["status"] == "CONFIRMED"
    assert confirm.json()["data"]["confirmed_at"] is not None

    inv_confirmed = client.get(f"/api/v1/inventory/{inv['id']}").json()["data"]
    assert inv_confirmed["total_stock"] == 0
    assert inv_confirmed["reserved_stock"] == 0
    assert inv_confirmed["available_stock"] == 0

    ord_confirmed = client.get(f"/api/v1/orders/{order['id']}").json()["data"]
    assert ord_confirmed["status"] == "CONFIRMED"

    # Cannot cancel a confirmed reservation
    cancel_after = client.post(f"/api/v1/reservations/{res_data['id']}/cancel")
    assert cancel_after.status_code == 409
    assert cancel_after.json()["code"] == "INVALID_RESERVATION_STATE"


@pytest.mark.integration
def test_reservation_cancel_releases_stock(client: TestClient) -> None:
    inv, order = _create_inventory_and_order(
        client, sku="LEG-CAN-1", total_stock=12, order_ref="ORD-CAN-1"
    )
    res_data = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-can-1"},
        json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": 5},
    ).json()["data"]

    cancel = client.post(f"/api/v1/reservations/{res_data['id']}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["data"]["status"] == "CANCELLED"
    assert cancel.json()["data"]["cancelled_at"] is not None

    inv_after = client.get(f"/api/v1/inventory/{inv['id']}").json()["data"]
    assert inv_after["total_stock"] == 12
    assert inv_after["reserved_stock"] == 0
    assert inv_after["available_stock"] == 12

    ord_after = client.get(f"/api/v1/orders/{order['id']}").json()["data"]
    assert ord_after["status"] == "CANCELLED"

    # Cannot confirm a cancelled reservation
    confirm_after = client.post(f"/api/v1/reservations/{res_data['id']}/confirm")
    assert confirm_after.status_code == 409
    assert confirm_after.json()["code"] == "INVALID_RESERVATION_STATE"


@pytest.mark.integration
def test_insufficient_stock_invalid_quantity_and_missing_entities(client: TestClient) -> None:
    inv, order = _create_inventory_and_order(
        client, sku="LEG-ERR-1", total_stock=3, order_ref="ORD-ERR-1"
    )
    insuff = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-insuff"},
        json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": 5},
    )
    assert insuff.status_code == 409
    assert insuff.json()["code"] == "INSUFFICIENT_STOCK"
    assert insuff.json()["details"] == {"requested_quantity": 5, "available_quantity": 3}

    for bad_qty in (0, -2):
        bad = client.post(
            "/api/v1/reservations",
            headers={"Idempotency-Key": f"key-bad-{bad_qty}"},
            json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": bad_qty},
        )
        assert bad.status_code == 422

    no_inv = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-no-inv"},
        json={"inventory_id": str(uuid.uuid4()), "order_id": order["id"], "quantity": 1},
    )
    assert no_inv.status_code == 404
    assert no_inv.json()["code"] == "INVENTORY_NOT_FOUND"

    no_ord = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-no-ord"},
        json={"inventory_id": inv["id"], "order_id": str(uuid.uuid4()), "quantity": 1},
    )
    assert no_ord.status_code == 404
    assert no_ord.json()["code"] == "ORDER_NOT_FOUND"

    no_res = client.get(f"/api/v1/reservations/{uuid.uuid4()}")
    assert no_res.status_code == 404
    assert no_res.json()["code"] == "RESERVATION_NOT_FOUND"


@pytest.mark.integration
def test_confirm_and_cancel_after_expiration_commits_stock_release(
    client: TestClient,
    db_session: Session,
) -> None:
    inv, order1 = _create_inventory_and_order(
        client, sku="LEG-EXP-API", total_stock=10, order_ref="ORD-EXP-API-1"
    )
    res1 = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-exp-api-1"},
        json={"inventory_id": inv["id"], "order_id": order1["id"], "quantity": 4},
    ).json()["data"]

    order2 = client.post(
        "/api/v1/orders",
        json={"order_reference": "ORD-EXP-API-2", "employee_reference": "EMP-2"},
    ).json()["data"]
    res2 = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-exp-api-2"},
        json={"inventory_id": inv["id"], "order_id": order2["id"], "quantity": 3},
    ).json()["data"]

    # Force both deadlines into the past
    past = utc_now() - timedelta(minutes=5)
    for res_id in (res1["id"], res2["id"]):
        row = db_session.get(Reservation, uuid.UUID(res_id))
        assert row is not None
        row.expires_at = past
    db_session.commit()

    confirm_resp = client.post(f"/api/v1/reservations/{res1['id']}/confirm")
    assert confirm_resp.status_code == 409
    assert confirm_resp.json()["code"] == "RESERVATION_EXPIRED"

    cancel_resp = client.post(f"/api/v1/reservations/{res2['id']}/cancel")
    assert cancel_resp.status_code == 409
    assert cancel_resp.json()["code"] == "RESERVATION_EXPIRED"

    # Both expirations MUST have committed their stock release!
    inv_after = client.get(f"/api/v1/inventory/{inv['id']}").json()["data"]
    assert inv_after["total_stock"] == 10
    assert inv_after["reserved_stock"] == 0
    assert inv_after["available_stock"] == 10

    for oid, rid in ((order1["id"], res1["id"]), (order2["id"], res2["id"])):
        assert client.get(f"/api/v1/orders/{oid}").json()["data"]["status"] == "EXPIRED"
        assert client.get(f"/api/v1/reservations/{rid}").json()["data"]["status"] == "EXPIRED"


@pytest.mark.integration
def test_fk_restrict_prevents_deleting_referenced_inventory(
    client: TestClient,
    db_session: Session,
) -> None:
    inv, order = _create_inventory_and_order(
        client, sku="LEG-FK-1", total_stock=5, order_ref="ORD-FK-1"
    )
    client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "key-fk-1"},
        json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": 1},
    )

    row = db_session.get(Inventory, uuid.UUID(inv["id"]))
    assert row is not None
    db_session.delete(row)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
