"""Validation of sales / purchases / income / expenses, before any database."""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.errors import http_error_from_db
from app.schemas.bookkeeping import TransactionCreate, VoidIn
from app.services.bookkeeping import request_hash
from tests.test_errors import db_error

PRODUCT = "00000000-0000-0000-0000-000000000001"


def test_sale_with_product_and_free_text_lines() -> None:
    sale = TransactionCreate(
        type="sale",
        items=[{"product_id": PRODUCT, "quantity": "2.5"}, {"name": "Tea", "quantity": "2", "unit_price": "25"}],
    )
    assert sale.items[0].quantity == Decimal("2.5") and sale.items[1].unit_price == Decimal("25")
    assert sale.payment_method == "cash"


def test_expense_defaults_category_to_other() -> None:
    assert TransactionCreate(type="expense", amount="500").category == "other"


@pytest.mark.parametrize(
    "body",
    [
        {"type": "sale"},  # no items
        {"type": "sale", "items": []},
        {"type": "sale", "items": [{"product_id": PRODUCT, "quantity": "1"}], "amount": "10"},
        {"type": "sale", "items": [{"product_id": PRODUCT, "quantity": "0"}]},
        {"type": "sale", "items": [{"product_id": PRODUCT, "quantity": "1.0005"}]},  # 3 dp max
        {"type": "sale", "items": [{"product_id": PRODUCT, "quantity": "1", "unit_price": "1.234"}]},
        {"type": "sale", "items": [{"product_id": PRODUCT, "name": "x", "quantity": "1"}]},
        {"type": "sale", "items": [{"name": "Tea", "quantity": "1"}]},  # free text needs a price
        {"type": "sale", "items": [{"product_id": PRODUCT, "quantity": "1"}] * 101},
        {"type": "expense"},  # no amount
        {"type": "expense", "amount": "0"},
        {"type": "expense", "amount": "-5"},
        {"type": "expense", "amount": "10", "category": "commission"},  # an income category
        {"type": "income", "amount": "10", "category": "rent"},  # an expense category
        {"type": "expense", "amount": "10", "items": [{"product_id": PRODUCT, "quantity": "1"}]},
        {"type": "expense", "amount": "10", "payment_method": "card"},
        {"type": "refund", "amount": "10"},
        {"type": "expense", "amount": "10", "total_amount": "10"},  # totals are never client-set
        {"type": "expense", "amount": "10", "occurred_at": "2026-12-13T10:00:00"},  # no time zone
        {"type": "expense", "amount": "10", "occurred_at": "2001-01-01T10:00:00+05:45"},  # before 2063 BS
    ],
)
def test_rejects(body: dict) -> None:
    with pytest.raises(ValidationError):
        TransactionCreate(**body)


def test_future_dates_rejected_but_small_clock_drift_allowed() -> None:
    now = datetime.now(UTC)
    TransactionCreate(type="expense", amount="1", occurred_at=now + timedelta(minutes=5))
    with pytest.raises(ValidationError):
        TransactionCreate(type="expense", amount="1", occurred_at=now + timedelta(hours=1))


def test_money_is_exact() -> None:
    expense = TransactionCreate(type="expense", amount="0.10")
    assert expense.amount + Decimal("0.20") == Decimal("0.30")
    assert TransactionCreate(type="expense", amount="0.1").model_dump(mode="json")["amount"] == "0.1"


def test_request_hash_tracks_the_body() -> None:
    a = TransactionCreate(type="expense", amount="500", category="transport")
    assert request_hash(a) == request_hash(TransactionCreate(type="expense", amount="500.00", category="transport"))
    utc = TransactionCreate(type="expense", amount="1", occurred_at="2026-12-01T04:15:00Z")
    npt = TransactionCreate(type="expense", amount="1", occurred_at="2026-12-01T10:00:00+05:45")
    assert request_hash(utc) == request_hash(npt)
    assert request_hash(a) != request_hash(TransactionCreate(type="expense", amount="501", category="transport"))


def test_void_needs_a_reason() -> None:
    assert VoidIn(reason="  wrong price ").reason == "wrong price"
    with pytest.raises(ValidationError):
        VoidIn(reason="   ")


@pytest.mark.parametrize(
    ("message", "status", "code"),
    [
        ("already_voided", 409, "already_voided"),
        ("transaction_not_found", 404, "transaction_not_found"),
        ("price_required", 422, "price_required"),
        ("idempotency_conflict", 422, "idempotency_conflict"),
        ("invalid_transaction", 422, "invalid_transaction"),
    ],
)
def test_database_errors_are_mapped(message: str, status: int, code: str) -> None:
    error = http_error_from_db(db_error(message))
    assert error is not None and error.status_code == status and error.detail["code"] == code


def test_no_float_in_money_code() -> None:
    """Exit criterion: no float anywhere money is handled."""
    app = Path(__file__).resolve().parents[1] / "app"
    for path in [*app.glob("**/bookkeeping.py"), *app.glob("**/inventory.py"), app / "core" / "bs_calendar.py"]:
        source = path.read_text(encoding="utf-8")
        # float(...), annotations like `: float` / `-> float` / `float |`.
        assert not re.search(r"\bfloat\s*\(|:\s*float\b|->\s*float\b|\bfloat\s*\|", source), path
