# Import all models here so Alembic's autogenerate can detect them.
from app.models.user import User  # noqa: F401
from app.models.conversation import Conversation, Message  # noqa: F401
from app.models.erp import Customer, Order, Product, Supplier, Warehouse  # noqa: F401
