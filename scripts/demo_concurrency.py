"""Live concurrent HTTP demonstration script proving zero overselling.

Usage:
    python scripts/demo_concurrency.py --base-url http://localhost:8000 --stock 20 --requests 50
"""

from __future__ import annotations

import argparse
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Demonstrate concurrency-safe inventory reservations via live REST API calls."
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Base URL of the running Inventory Reservation Engine API.",
    )
    parser.add_argument("--stock", type=int, default=20, help="Initial demo item stock.")
    parser.add_argument("--requests", type=int, default=50, help="Total concurrent requests.")
    parser.add_argument("--workers", type=int, default=15, help="ThreadPoolExecutor worker count.")
    parser.add_argument("--quantity", type=int, default=1, help="Quantity requested per order.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    base_url = args.base_url.rstrip("/")
    sku = f"DEMO-{uuid.uuid4().hex[:10].upper()}"

    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        inv_resp = client.post(
            "/api/v1/inventory",
            json={
                "sku": sku,
                "name": "Concurrency Demo Legal Folder",
                "category": "Demo",
                "total_stock": args.stock,
            },
        )
        inv_resp.raise_for_status()
        inventory_id = inv_resp.json()["data"]["id"]

        order_ids: list[str] = []
        for idx in range(args.requests):
            ord_resp = client.post(
                "/api/v1/orders",
                json={
                    "order_reference": f"ORD-{sku}-{idx:04d}",
                    "employee_reference": f"EMP-DEMO-{idx:04d}",
                },
            )
            ord_resp.raise_for_status()
            order_ids.append(ord_resp.json()["data"]["id"])

    def attempt_reservation(order_id: str) -> str:
        with httpx.Client(base_url=base_url, timeout=30.0) as thread_client:
            resp = thread_client.post(
                "/api/v1/reservations",
                headers={"Idempotency-Key": f"demo-{sku}-{order_id}"},
                json={
                    "inventory_id": inventory_id,
                    "order_id": order_id,
                    "quantity": args.quantity,
                },
            )
            body = resp.json()
            if resp.status_code == 201 and body.get("code") == "RESERVATION_CREATED":
                return "SUCCESS"
            if resp.status_code == 409 and body.get("code") == "INSUFFICIENT_STOCK":
                return "INSUFFICIENT_STOCK"
            return f"UNEXPECTED:{resp.status_code}:{body.get('code')}"

    success_count = 0
    insufficient_count = 0
    unexpected: list[str] = []

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(attempt_reservation, oid) for oid in order_ids]
        for future in as_completed(futures):
            outcome = future.result()
            if outcome == "SUCCESS":
                success_count += 1
            elif outcome == "INSUFFICIENT_STOCK":
                insufficient_count += 1
            else:
                unexpected.append(outcome)

    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        final_resp = client.get(f"/api/v1/inventory/{inventory_id}")
        final_resp.raise_for_status()
        final_data = final_resp.json()["data"]

    expected_success = min(args.requests, args.stock // args.quantity)
    reserved = final_data["reserved_stock"]
    available = final_data["available_stock"]
    oversold = max(0, reserved - final_data["total_stock"])

    print(f"SKU:                     {sku}")
    print(f"Initial stock:           {args.stock}")
    print(f"Concurrent requests:     {args.requests} (qty={args.quantity}, workers={args.workers})")
    print(f"Successful reservations: {success_count}")
    print(f"Insufficient stock:      {insufficient_count}")
    print(f"Unexpected failures:     {len(unexpected)}")
    print(f"Final reserved stock:    {reserved}")
    print(f"Final available stock:   {available}")
    print(f"Oversold quantity:       {oversold}")

    invariant_ok = (
        oversold == 0
        and available >= 0
        and len(unexpected) == 0
        and success_count == expected_success
        and reserved == success_count * args.quantity
    )
    if not invariant_ok:
        print("FAIL: Concurrency invariant violated!", file=sys.stderr)
        if unexpected:
            print(f"Unexpected errors: {unexpected[:10]}", file=sys.stderr)
        return 1

    print("PASS: Zero overselling verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
