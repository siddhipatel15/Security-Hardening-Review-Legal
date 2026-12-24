"""Integration tests verifying English, Hindi, and Gujarati API localization."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
@pytest.mark.parametrize(
    ("accept_lang", "expected_lang", "expected_msg"),
    [
        (None, "en", "Reservation created successfully."),
        ("en-US", "en", "Reservation created successfully."),
        ("hi", "hi", "आरक्षण सफलतापूर्वक बनाया गया।"),
        ("hi-IN", "hi", "आरक्षण सफलतापूर्वक बनाया गया।"),
        ("gu", "gu", "અનામત સફળતાપૂર્વક બનાવવામાં આવી છે."),
        ("gu-IN", "gu", "અનામત સફળતાપૂર્વક બનાવવામાં આવી છે."),
        ("fr-FR", "en", "Reservation created successfully."),
    ],
)
def test_localized_reservation_creation_and_content_language_header(
    client: TestClient,
    accept_lang: str | None,
    expected_lang: str,
    expected_msg: str,
) -> None:
    inv = client.post(
        "/api/v1/inventory",
        json={
            "sku": f"LEG-LOC-{uuid.uuid4().hex[:8]}",
            "name": "Legal Folder",
            "category": "Stationery",
            "total_stock": 10,
        },
    ).json()["data"]
    order = client.post(
        "/api/v1/orders",
        json={
            "order_reference": f"ORD-LOC-{uuid.uuid4().hex[:8]}",
            "employee_reference": "EMP-1",
        },
    ).json()["data"]

    headers = {"Idempotency-Key": f"loc-{uuid.uuid4().hex}"}
    if accept_lang is not None:
        headers["Accept-Language"] = accept_lang

    resp = client.post(
        "/api/v1/reservations",
        headers=headers,
        json={"inventory_id": inv["id"], "order_id": order["id"], "quantity": 2},
    )
    assert resp.status_code == 201
    assert resp.headers["Content-Language"] == expected_lang
    assert resp.json()["message"] == expected_msg
    assert resp.json()["code"] == "RESERVATION_CREATED"


@pytest.mark.integration
def test_localized_error_and_validation_responses(client: TestClient) -> None:
    # 404 in Hindi
    not_found_hi = client.get(
        f"/api/v1/inventory/{uuid.uuid4()}",
        headers={"Accept-Language": "hi-IN"},
    )
    assert not_found_hi.status_code == 404
    assert not_found_hi.headers["Content-Language"] == "hi"
    assert not_found_hi.json()["code"] == "INVENTORY_NOT_FOUND"
    assert not_found_hi.json()["message"] == "इन्वेंट्री आइटम नहीं मिला।"

    # Validation error (quantity <= 0) in Gujarati
    val_gu = client.post(
        "/api/v1/reservations",
        headers={"Accept-Language": "gu", "Idempotency-Key": "val-gu-1"},
        json={
            "inventory_id": str(uuid.uuid4()),
            "order_id": str(uuid.uuid4()),
            "quantity": 0,
        },
    )
    assert val_gu.status_code == 422
    assert val_gu.headers["Content-Language"] == "gu"
    assert val_gu.json()["code"] == "VALIDATION_ERROR"
    assert val_gu.json()["message"] == "જથ્થો શૂન્ય કરતાં વધારે હોવો જોઈએ."
