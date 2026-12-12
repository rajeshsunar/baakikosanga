"""ORM models. Import every model module here so Alembic autogenerate sees it.

Tables are added phase by phase, following docs/01-database-schema.md.
"""

from app.models.identity import Business, BusinessMember, User
from app.models.inventory import Inventory, Product, ProductCategory, StockMovement

__all__ = ["Business", "BusinessMember", "Inventory", "Product", "ProductCategory", "StockMovement", "User"]
