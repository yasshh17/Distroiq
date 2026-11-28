import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def _row(mapping: dict) -> dict:
    """Serialize a SQLAlchemy RowMapping to a plain JSON-safe dict."""
    out = {}
    for k, v in mapping.items():
        if isinstance(v, Decimal):
            out[k] = float(v)
        elif isinstance(v, uuid.UUID):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


async def get_critical_stock(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        text("""
            SELECT
                p.sku,
                p.name            AS product_name,
                p.category,
                p.stock_level,
                p.reorder_threshold,
                p.reorder_quantity,
                p.unit_cost,
                p.bin_location,
                w.name            AS warehouse_name,
                w.location        AS warehouse_location,
                s.name            AS supplier_name,
                s.contact_email   AS supplier_email,
                s.lead_days
            FROM products p
            JOIN warehouses w ON w.id = p.warehouse_id
            JOIN suppliers  s ON s.id = p.supplier_id
            WHERE p.stock_level <= p.reorder_threshold
            ORDER BY p.stock_level ASC, p.sku
        """)
    )
    return [_row(r) for r in result.mappings().all()]


async def get_inactive_customers(db: AsyncSession, days: int = 60) -> list[dict]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        text("""
            SELECT
                c.name,
                c.email,
                c.account_tier,
                c.annual_spend,
                c.assigned_rep,
                MAX(o.order_date)                         AS last_order_date,
                COUNT(o.id)                               AS total_orders
            FROM customers c
            LEFT JOIN orders o ON o.customer_id = c.id
            GROUP BY c.id, c.name, c.email, c.account_tier, c.annual_spend, c.assigned_rep
            HAVING MAX(o.order_date) < :cutoff
                OR MAX(o.order_date) IS NULL
            ORDER BY last_order_date ASC NULLS FIRST
        """),
        {"cutoff": cutoff},
    )
    return [_row(r) for r in result.mappings().all()]


async def get_supplier_for_sku(db: AsyncSession, sku_fragment: str) -> list[dict]:
    if not sku_fragment:
        return []
    result = await db.execute(
        text("""
            SELECT
                p.sku,
                p.name            AS product_name,
                p.category,
                p.stock_level,
                p.reorder_threshold,
                p.reorder_quantity,
                p.unit_cost,
                s.name            AS supplier_name,
                s.contact_name    AS supplier_contact,
                s.contact_email   AS supplier_email,
                s.phone           AS supplier_phone,
                s.lead_days
            FROM products p
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE p.sku ILIKE :frag
            ORDER BY p.sku
        """),
        {"frag": f"%{sku_fragment}%"},
    )
    return [_row(r) for r in result.mappings().all()]


async def get_warehouse_utilization(db: AsyncSession) -> list[dict]:
    result = await db.execute(
        text("""
            SELECT
                name,
                location,
                capacity_units,
                current_units,
                ROUND(
                    current_units::numeric / NULLIF(capacity_units, 0) * 100,
                    1
                ) AS pct_utilized
            FROM warehouses
            ORDER BY pct_utilized DESC NULLS LAST
        """)
    )
    return [_row(r) for r in result.mappings().all()]


async def get_open_orders_due_soon(db: AsyncSession, hours: int = 48) -> list[dict]:
    now = datetime.now(timezone.utc)
    deadline = now + timedelta(hours=hours)
    result = await db.execute(
        text("""
            SELECT
                o.order_number,
                o.status,
                o.quantity,
                o.unit_price,
                o.order_date,
                o.ship_date,
                c.name   AS customer_name,
                c.account_tier,
                p.sku    AS product_sku,
                p.name   AS product_name
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            JOIN products  p ON p.id = o.product_id
            WHERE o.status IN ('Open', 'Picked')
              AND o.ship_date BETWEEN :now AND :deadline
            ORDER BY o.ship_date ASC
        """),
        {"now": now, "deadline": deadline},
    )
    return [_row(r) for r in result.mappings().all()]


async def get_summary(db: AsyncSession) -> dict:
    warehouse_count = await db.scalar(text("SELECT COUNT(*) FROM warehouses"))
    supplier_count  = await db.scalar(text("SELECT COUNT(*) FROM suppliers"))
    product_count   = await db.scalar(text("SELECT COUNT(*) FROM products"))
    customer_count  = await db.scalar(text("SELECT COUNT(*) FROM customers"))
    order_count     = await db.scalar(text("SELECT COUNT(*) FROM orders"))

    critical_result = await db.execute(
        text("""
            SELECT p.sku, p.name, p.stock_level, p.reorder_threshold
            FROM products p
            WHERE p.stock_level <= p.reorder_threshold
            ORDER BY p.stock_level ASC
            LIMIT 5
        """)
    )
    critical_skus = [_row(r) for r in critical_result.mappings().all()]

    over_cap_result = await db.execute(
        text("""
            SELECT name, location,
                   ROUND(current_units::numeric / NULLIF(capacity_units, 0) * 100, 1) AS pct_utilized
            FROM warehouses
            WHERE current_units::numeric / NULLIF(capacity_units, 0) > 0.85
            ORDER BY pct_utilized DESC
        """)
    )
    over_capacity = [_row(r) for r in over_cap_result.mappings().all()]

    return {
        "totals": {
            "warehouses": warehouse_count,
            "suppliers": supplier_count,
            "products": product_count,
            "customers": customer_count,
            "orders": order_count,
        },
        "critical_skus_sample": critical_skus,
        "over_capacity_warehouses": over_capacity,
    }
