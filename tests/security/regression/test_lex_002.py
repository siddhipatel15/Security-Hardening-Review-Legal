"""Regression test for LEX-002: Ownership enforcement (BOLA/IDOR) & scoped idempotency."""

from __future__ import annotations

from typing import Any


def test_cross_user_order_and_reservation_access_blocked(security_env: dict[str, Any]) -> None:
    client = security_env["client"]
    lawyer_a = security_env["lawyer_a"]
    lawyer_b = security_env["lawyer_b"]
    item = security_env["item"]

    hdr_a = {"Authorization": f"Bearer {security_env['token_for'](lawyer_a)}"}
    hdr_b = {"Authorization": f"Bearer {security_env['token_for'](lawyer_b)}"}

    # Lawyer A attempts to spoof Lawyer B's employee_reference; server must override with A's.
    ord_resp = client.post(
        "/api/v1/orders",
        headers=hdr_a,
        json={"order_reference": "ORD-SEC-001", "employee_reference": lawyer_b.employee_reference},
    )
    assert ord_resp.status_code == 201
    order_data = ord_resp.json()["data"]
    assert order_data["employee_reference"] == lawyer_a.employee_reference
    assert order_data["owner_user_id"] == str(lawyer_a.id)
    order_a_id = order_data["id"]

    # Lawyer B cannot read Lawyer A's order or filter by Lawyer A's employee_reference.
    assert client.get(f"/api/v1/orders/{order_a_id}", headers=hdr_b).status_code == 403
    list_b = client.get(
        f"/api/v1/orders?employee_reference={lawyer_a.employee_reference}", headers=hdr_b
    )
    assert list_b.status_code == 200
    assert list_b.json()["data"]["pagination"]["total"] == 0

    # Lawyer A reserves stock using key "shared-key-001".
    res_a = client.post(
        "/api/v1/reservations",
        headers={**hdr_a, "Idempotency-Key": "shared-key-001"},
        json={"order_id": order_a_id, "inventory_id": str(item.id), "quantity": 2},
    )
    assert res_a.status_code == 201
    res_a_id = res_a.json()["data"]["id"]

    # Lawyer B cannot read, confirm, or cancel Lawyer A's reservation.
    assert client.get(f"/api/v1/reservations/{res_a_id}", headers=hdr_b).status_code == 403
    assert client.post(f"/api/v1/reservations/{res_a_id}/confirm", headers=hdr_b).status_code == 403
    assert client.post(f"/api/v1/reservations/{res_a_id}/cancel", headers=hdr_b).status_code == 403

    # Lawyer B using the SAME Idempotency-Key against B's own order must NOT replay A's record!
    ord_b = client.post("/api/v1/orders", headers=hdr_b, json={"order_reference": "ORD-SEC-002"})
    assert ord_b.status_code == 201
    res_b = client.post(
        "/api/v1/reservations",
        headers={**hdr_b, "Idempotency-Key": "shared-key-001"},
        json={"order_id": ord_b.json()["data"]["id"], "inventory_id": str(item.id), "quantity": 1},
    )
    assert res_b.status_code == 201
    assert res_b.json()["data"]["id"] != res_a_id
