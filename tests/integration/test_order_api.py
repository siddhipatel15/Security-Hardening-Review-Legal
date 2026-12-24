"""Integration tests for order API endpoints against PostgreSQL."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_create_retrieve_and_list_orders(client: TestClient) -> None:
    create = client.post(
        "/api/v1/orders",
        json={"order_reference": "ORD-2026-001", "employee_reference": "EMP-LAW-10"},
    )
    assert create.status_code == 201
    order = create.json()["data"]
    assert order["status"] == "PENDING"
    assert order["order_reference"] == "ORD-2026-001"

    get_resp = client.get(f"/api/v1/orders/{order['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["id"] == order["id"]

    list_resp = client.get("/api/v1/orders?status=PENDING&employee_reference=EMP-LAW-10")
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["pagination"]["total"] == 1


@pytest.mark.integration
def test_duplicate_order_reference_and_missing_order(client: TestClient) -> None:
    payload = {"order_reference": "ORD-DUP-001", "employee_reference": "EMP-1"}
    assert client.post("/api/v1/orders", json=payload).status_code == 201
    dup = client.post("/api/v1/orders", json=payload)
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_ORDER_REFERENCE"

    missing = client.get(f"/api/v1/orders/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "ORDER_NOT_FOUND"
