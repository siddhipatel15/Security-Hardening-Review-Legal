"""Integration tests for inventory API endpoints against PostgreSQL."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_create_retrieve_and_update_inventory(client: TestClient) -> None:
    create_resp = client.post(
        "/api/v1/inventory",
        json={
            "sku": "LEG-101",
            "name": "Legal Document Folder",
            "description": "A4 reinforced case folder",
            "category": "Stationery",
            "total_stock": 50,
        },
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["success"] is True
    assert body["code"] == "INVENTORY_CREATED"
    assert body["data"]["sku"] == "LEG-101"
    assert body["data"]["total_stock"] == 50
    assert body["data"]["reserved_stock"] == 0
    assert body["data"]["available_stock"] == 50
    item_id = body["data"]["id"]

    get_resp = client.get(f"/api/v1/inventory/{item_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["id"] == item_id

    patch_resp = client.patch(
        f"/api/v1/inventory/{item_id}",
        json={"name": "Deluxe Legal Document Folder", "category": "Filing"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["name"] == "Deluxe Legal Document Folder"
    assert patch_resp.json()["data"]["category"] == "Filing"


@pytest.mark.integration
def test_list_search_and_paginate_inventory(client: TestClient) -> None:
    for idx in range(5):
        resp = client.post(
            "/api/v1/inventory",
            json={
                "sku": f"LEG-LIST-{idx}",
                "name": f"Law Book Volume {idx}" if idx < 3 else f"Office Printer {idx}",
                "category": "Books" if idx < 3 else "Equipment",
                "total_stock": 10 + idx,
            },
        )
        assert resp.status_code == 201

    list_resp = client.get("/api/v1/inventory?page=1&page_size=2")
    assert list_resp.status_code == 200
    data = list_resp.json()["data"]
    assert len(data["items"]) == 2
    assert data["pagination"]["total"] == 5
    assert data["pagination"]["total_pages"] == 3

    search_resp = client.get("/api/v1/inventory?search=Law%20Book")
    assert search_resp.status_code == 200
    assert search_resp.json()["data"]["pagination"]["total"] == 3

    sku_resp = client.get("/api/v1/inventory?search=LEG-LIST-4")
    assert sku_resp.status_code == 200
    assert sku_resp.json()["data"]["pagination"]["total"] == 1

    cat_resp = client.get("/api/v1/inventory?category=Equipment")
    assert cat_resp.status_code == 200
    assert cat_resp.json()["data"]["pagination"]["total"] == 2


@pytest.mark.integration
def test_duplicate_sku_rejected(client: TestClient) -> None:
    payload = {
        "sku": "LEG-DUP",
        "name": "Archive Box",
        "category": "Storage",
        "total_stock": 20,
    }
    assert client.post("/api/v1/inventory", json=payload).status_code == 201
    dup = client.post("/api/v1/inventory", json=payload)
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_SKU"


@pytest.mark.integration
def test_negative_stock_and_missing_inventory_rejected(client: TestClient) -> None:
    neg = client.post(
        "/api/v1/inventory",
        json={
            "sku": "LEG-NEG",
            "name": "Invalid",
            "category": "Test",
            "total_stock": -5,
        },
    )
    assert neg.status_code == 422
    assert neg.json()["code"] == "VALIDATION_ERROR"

    missing = client.get(f"/api/v1/inventory/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "INVENTORY_NOT_FOUND"


@pytest.mark.integration
def test_adjust_stock_and_reject_below_reserved(client: TestClient) -> None:
    inv = client.post(
        "/api/v1/inventory",
        json={
            "sku": "LEG-ADJ",
            "name": "Office Laptop",
            "category": "Equipment",
            "total_stock": 10,
        },
    ).json()["data"]
    order = client.post(
        "/api/v1/orders",
        json={"order_reference": "ORD-ADJ-1", "employee_reference": "EMP-1"},
    ).json()["data"]

    res = client.post(
        "/api/v1/reservations",
        headers={"Idempotency-Key": "idem-adj-1"},
        json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": 6},
    )
    assert res.status_code == 201

    # Valid upward adjustment via delta
    up = client.post(f"/api/v1/inventory/{inv['id']}/adjust-stock", json={"delta": 5})
    assert up.status_code == 200
    assert up.json()["data"]["total_stock"] == 15
    assert up.json()["data"]["available_stock"] == 9

    # Valid downward adjustment via absolute total_stock equal to reserved
    exact = client.post(f"/api/v1/inventory/{inv['id']}/adjust-stock", json={"total_stock": 6})
    assert exact.status_code == 200
    assert exact.json()["data"]["total_stock"] == 6
    assert exact.json()["data"]["available_stock"] == 0

    # Invalid adjustment below reserved stock
    below = client.post(f"/api/v1/inventory/{inv['id']}/adjust-stock", json={"total_stock": 5})
    assert below.status_code == 409
    assert below.json()["code"] == "INVALID_STOCK_ADJUSTMENT"

    # Negative target via delta
    neg_delta = client.post(f"/api/v1/inventory/{inv['id']}/adjust-stock", json={"delta": -10})
    assert neg_delta.status_code == 400
    assert neg_delta.json()["code"] == "INVALID_QUANTITY"
