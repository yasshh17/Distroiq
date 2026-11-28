#!/usr/bin/env python3
"""
Stage A: Ground-truth queries against the live database.

Run from backend/ dir:
    cd /path/to/DistroIQ/backend
    .venv/bin/python ../scripts/check_erp_data.py

Prints JSON results for all Stage A verification queries.
"""
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import text  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.services.erp.queries import (  # noqa: E402
    get_critical_stock,
    get_inactive_customers,
    get_warehouse_utilization,
    get_summary,
)


def dump(label: str, data) -> None:
    print(f"\n{'═' * 60}")
    print(f"  {label}")
    print('═' * 60)
    print(json.dumps(data, indent=2, default=str))


async def main():
    print(f"Connecting to database...")
    print(f"Run timestamp: {datetime.now(timezone.utc).isoformat()}")

    async with AsyncSessionLocal() as db:
        # ── A1: MO-7 prefix products ──────────────────────────────────────
        result = await db.execute(
            text("""
                SELECT p.sku, p.name, p.stock_level, p.reorder_threshold,
                       s.name AS supplier_name, s.contact_email, s.lead_days
                FROM products p
                JOIN suppliers s ON s.id = p.supplier_id
                WHERE p.sku ILIKE 'MO-7%'
                ORDER BY p.sku
            """)
        )
        rows = [dict(r) for r in result.mappings().all()]
        dump("A1 — Products with SKU matching 'MO-7%'", rows)

        # ── A2: All critical stock (stock <= threshold) ────────────────────
        critical = await get_critical_stock(db)
        dump("A2 — Critical stock (stock_level <= reorder_threshold)", critical)

        # ── A3: Warehouse utilization > 85% ───────────────────────────────
        all_warehouses = await get_warehouse_utilization(db)
        over_85 = [w for w in all_warehouses if (w.get("pct_utilized") or 0) > 85]
        dump("A3 — Warehouses above 85% utilization", over_85)
        print(f"\n  (All warehouses for reference:)")
        for w in all_warehouses:
            print(f"    {w['name']}: {w['pct_utilized']}%")

        # ── A4: Inactive customers (no order in 60+ days) ─────────────────
        inactive = await get_inactive_customers(db, days=60)
        dump("A4 — Inactive customers (last order > 60 days ago)", inactive)
        print(f"\n  Total inactive: {len(inactive)}")

        # ── A5: Open orders due in next 48h ───────────────────────────────
        now = datetime.now(timezone.utc)
        deadline = now + timedelta(hours=48)
        result = await db.execute(
            text("""
                SELECT o.order_number, o.status, o.ship_date,
                       c.name AS customer_name, p.sku, p.name AS product_name,
                       o.quantity
                FROM orders o
                JOIN customers c ON c.id = o.customer_id
                JOIN products  p ON p.id = o.product_id
                WHERE o.status IN ('Open','Picked')
                  AND o.ship_date BETWEEN :now AND :deadline
                ORDER BY o.ship_date ASC
            """),
            {"now": now, "deadline": deadline},
        )
        due_soon = [dict(r) for r in result.mappings().all()]
        dump("A5 — Open orders due in next 48h", due_soon)

        # ── Summary ───────────────────────────────────────────────────────
        summary = await get_summary(db)
        dump("Summary — table counts", summary)

    print(f"\n{'═' * 60}")
    print("  Ground truth complete. Use these values to verify Stage B.")
    print('═' * 60)


if __name__ == "__main__":
    asyncio.run(main())
