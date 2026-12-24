"""Integration tests for idempotency keys, payload mismatch, and duplicate orders."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_idempotency_replay_conflict_and_duplicate_order(client: TestClient) -> None:
    inv = client.post(
        "/api/v1/inventory",
        json={
            "sku": "LEG-IDEM-1",
            "name": "Reference Book",
            "category": "Books",
            "total_stock": 20,
        },
    ).json()["data"]
    order1 = client.post(
        "/api/v1/orders",
        json={"order_reference": "ORD-IDEM-1", "employee_reference": "EMP-1"},
    ).json()["data"]
    order2 = client.post(
        "/api/v1/orders",
        json={"order_reference": "ORD-IDEM-2", "employee_reference": "EMP-2"},
    ).json()["data"]

    payload = {"inventory_id": inv["id"], "order_id": order1["id"], "quantity": 3}

    # Missing Idempotency-Key header
    missing = client.post("/api/v1/reservations", json=payload)
    assert missing.status_code == 422
    assert missing.json()["code"] == "VALIDATION_ERROR"

    # First creation -> 201
    first = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "idem-shared-1"},
        json=payload,
    )
    assert first.status_code == 201
    assert first.json()["code"] == "RESERVATION_CREATED"
    first_id = first.json()["data"]["id"]

    # Replay same key + same payload -> 200 with existing reservation
    replay = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "idem-shared-1"},
        json=payload,
    )
    assert replay.status_code == 200
    assert replay.json()["code"] == "RESERVATION_REPLAYED"
    assert replay.json()["data"]["id"] == first_id

    # Same key + different quantity -> 409 conflict
    conflict = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "idem-shared-1"},
        json={"inventory_id": inv["id"], "order_id": order1["id"], "quantity": 5},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"

    # Different key + same order -> 409 duplicate order reservation
    dup_order = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "idem-different-key"},
        json=payload,
    )
    assert dup_order.status_code == 409
    assert dup_order.json()["code"] == "DUPLICATE_ORDER"

    # Confirm twice -> idempotent, total_stock reduced only once
    c1 = client.post(f"/api/v1/reservations/{first_id}/confirm")
    c2 = client.post(f"/api/v1/reservations/{first_id}/confirm")
    assert c1.status_code == 200
    assert c1.json()["code"] == "RESERVATION_CONFIRMED"
    assert c2.status_code == 200
    assert c2.json()["code"] == "RESERVATION_ALREADY_CONFIRMED"

    inv_after = client.get(f"/api/v1/inventory/{inv['id']}").json()["data"]
    assert inv_after["total_stock"] == 17
    assert inv_after["reserved_stock"] == 0

    # Reserve and cancel twice -> idempotent, stock released only once
    res2 = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "idem-order-2"},
        json={"inventory_id": inv["id"], "order_id": order2["id"], "quantity": 4},
    ).json()["data"]
    k1 = client.post(f"/api/v1/reservations/{res2['id']}/cancel")
    k2 = client.post(f"/api/v1/reservations/{res2['id']}/cancel")
    assert k1.status_code == 200
    assert k1.json()["code"] == "RESERVATION_CANCELLED"
    assert k2.status_code == 200
    assert k2.json()["code"] == "RESERVATION_ALREADY_CANCELLED"

    inv_final = client.get(f"/api/v1/inventory/{inv['id']}").json()["data"]
    assert inv_final["total_stock"] == 17
    assert inv_final["reserved_stock"] == 0
