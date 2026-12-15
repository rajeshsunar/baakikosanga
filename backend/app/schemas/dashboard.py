"""The home screen in one request: stock figures and today's money."""

from pydantic import BaseModel

from app.schemas.bookkeeping import MoneyDashboard
from app.schemas.credit import CreditSummary
from app.schemas.inventory import StockSummary


class DashboardOut(BaseModel):
    stock: StockSummary
    money: MoneyDashboard
    credit: CreditSummary
