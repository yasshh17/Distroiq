"""enable RLS on public tables and drop duplicate unique indexes

Revision ID: 5d1c6a8e2b74
Revises: 9b4e2c7f1a3d
Create Date: 2026-12-08 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "5d1c6a8e2b74"
down_revision: Union[str, None] = "9b4e2c7f1a3d"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

RLS_TABLES = (
    "alembic_version",
    "users",
    "conversations",
    "messages",
    "warehouses",
    "suppliers",
    "products",
    "customers",
    "orders",
)

# Each of these shadows the unique constraint on the same column, which already
# indexes it; the constraint's index stays and keeps enforcing uniqueness.
DUPLICATE_INDEXES = (
    ("users", "ix_users_email"),
    ("products", "ix_products_sku"),
    ("orders", "ix_orders_order_number"),
)


def upgrade() -> None:
    # No policies: the app never reads these through PostgREST, and the backend
    # connects as the owning `postgres` role, which is exempt from RLS.
    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")

    for table, index in DUPLICATE_INDEXES:
        op.drop_index(index, table_name=table)


def downgrade() -> None:
    op.create_index("ix_orders_order_number", "orders", ["order_number"], unique=True)
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
