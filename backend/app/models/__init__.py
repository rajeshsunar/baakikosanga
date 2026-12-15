"""ORM models. Import every model module here so Alembic autogenerate sees it.

Tables are added phase by phase, following docs/01-database-schema.md.
"""

from app.models.assistant import AssistantConversation, AssistantMessage, PendingAction
from app.models.bills import Bill, BillItem
from app.models.bookkeeping import Transaction, TransactionItem
from app.models.credit import CreditEntry, Customer
from app.models.identity import Business, BusinessMember, StaffInvite, User
from app.models.inventory import Inventory, Product, ProductCategory, StockMovement

__all__ = [
    "AssistantConversation", "AssistantMessage", "PendingAction",
    "Bill", "BillItem",
    "CreditEntry", "Customer",
    "Business", "BusinessMember", "StaffInvite", "Inventory", "Product", "ProductCategory", "StockMovement",
    "Transaction",
    "TransactionItem",
    "User",
]
