"""Idempotent seed script inserting sample corporate law firm inventory items."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select  # noqa: E402

from app.core.database import get_session_factory  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.models.inventory import Inventory  # noqa: E402

SAMPLE_INVENTORY: list[dict[str, object]] = [
    {
        "sku": "LEG-001",
        "name": "Legal Document Folder",
        "description": "Heavy-duty A4 legal document folder for client case files.",
        "category": "Stationery",
        "total_stock": 100,
    },
    {
        "sku": "LEG-002",
        "name": "Office Notebook",
        "description": "Hardcover ruled legal pad and conference notebook.",
        "category": "Stationery",
        "total_stock": 75,
    },
    {
        "sku": "LEG-003",
        "name": "Printer Paper Pack",
        "description": "500-sheet A4 archival-grade legal printer paper ream.",
        "category": "Stationery",
        "total_stock": 50,
    },
    {
        "sku": "LEG-004",
        "name": "Legal Reference Book",
        "description": "Annotated corporate and commercial law desk reference.",
        "category": "Reference Books",
        "total_stock": 25,
    },
    {
        "sku": "LEG-005",
        "name": "Office Laptop",
        "description": "Encrypted corporate laptop issued to legal associates.",
        "category": "Equipment",
        "total_stock": 10,
    },
    {
        "sku": "LEG-006",
        "name": "Archive Storage Box",
        "description": "Reinforced box for closed case-file archiving.",
        "category": "Storage",
        "total_stock": 40,
    },
]


def seed_inventory() -> tuple[int, int]:
    """Insert missing sample SKUs without duplicating existing records."""
    configure_logging()
    logger = get_logger(__name__)
    session = get_session_factory()()
    inserted = 0
    skipped = 0
    try:
        for entry in SAMPLE_INVENTORY:
            sku = str(entry["sku"])
            existing = session.execute(
                select(Inventory).where(Inventory.sku == sku)
            ).scalar_one_or_none()
            if existing is not None:
                skipped += 1
                continue

            session.add(
                Inventory(
                    sku=sku,
                    name=str(entry["name"]),
                    description=str(entry["description"]),
                    category=str(entry["category"]),
                    total_stock=int(entry["total_stock"]),  # type: ignore[arg-type]
                    reserved_stock=0,
                )
            )
            inserted += 1

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    logger.info(
        "Seed completed: inserted=%d skipped=%d",
        inserted,
        skipped,
        extra={"operation": "seed_inventory", "outcome": "completed"},
    )
    print(f"Seed complete: {inserted} inserted, {skipped} already present.")
    return inserted, skipped


if __name__ == "__main__":
    seed_inventory()
