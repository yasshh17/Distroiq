import json
import re
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.erp.queries import (
    get_critical_stock,
    get_inactive_customers,
    get_open_orders_due_soon,
    get_supplier_for_sku,
    get_summary,
    get_warehouse_utilization,
)


async def build_erp_context(message: str, db: AsyncSession) -> str:
    msg = message.lower()
    sku_match = re.search(r"[A-Z]{2,4}-\d+", message, re.IGNORECASE)

    has_supplier_intent = any(
        kw in msg for kw in ("email", "draft", "supplier", "reorder email")
    )
    has_warehouse_intent = any(
        kw in msg for kw in ("warehouse", "capacity", "utilization", "85%", "85 percent")
    )
    has_customer_intent = any(
        kw in msg for kw in ("customer", "haven't", "havent", "inactive", "lapsed",
                             "60 day", "60-day", "reordered", "last order")
    )
    has_stock_intent = any(
        kw in msg for kw in ("low", "critical", "stock", "inventory", "sku",
                             "out of", "reorder", "threshold")
    ) and not has_supplier_intent
    has_order_intent = any(
        kw in msg for kw in ("open order", "ship date", "shipping", "due", "48 hour",
                             "dispatch", "pick list", "fulfilment", "fulfillment")
    )

    results: dict = {}

    if has_supplier_intent:
        sku_fragment = sku_match.group(0) if sku_match else None
        rows = await get_supplier_for_sku(db, sku_fragment or "")
        results["supplier_and_sku"] = rows

    if has_warehouse_intent:
        results["warehouse_utilization"] = await get_warehouse_utilization(db)

    if has_customer_intent:
        results["inactive_customers"] = await get_inactive_customers(db, days=60)

    if has_stock_intent:
        results["critical_stock"] = await get_critical_stock(db)

    if has_order_intent:
        results["open_orders_due_soon"] = await get_open_orders_due_soon(db, hours=48)

    if not results:
        results["summary"] = await get_summary(db)

    timestamp = datetime.now(timezone.utc).isoformat()
    body = json.dumps(results, indent=2, default=str)
    return (
        f'<erp_data source="live_database" timestamp="{timestamp}">\n'
        f"{body}\n"
        f"</erp_data>"
    )
