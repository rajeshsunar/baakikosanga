from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.errors import http_error_from_db
from app.schemas.inventory import ProductCreate, ProductOut, ProductUpdate, StockChange
from tests.test_errors import db_error


def test_quantities_and_money_stay_decimal() -> None:
    product = ProductCreate(name="Rice", unit="kg", selling_price="185.5", opening_stock="2.5")
    assert product.opening_stock == Decimal("2.5") and isinstance(product.selling_price, Decimal)


@pytest.mark.parametrize(
    "fields",
    [
        {"selling_price": "1.234"},  # money has 2 dp
        {"opening_stock": "1.0005"},  # quantity has 3 dp
        {"selling_price": "-1"},
        {"opening_stock": "99999999999999"},  # beyond NUMERIC(14,3)
        {"unit": "dozen"},
        {"name": "   "},
        {"aliases": ["x" * 61]},
        {"opening_stock": "1", "track_stock": False},
        {"business_id": "00000000-0000-0000-0000-000000000000"},  # not client-settable
    ],
)
def test_product_create_rejects(fields: dict) -> None:
    with pytest.raises(ValidationError):
        ProductCreate(**({"name": "Rice"} | fields))


def test_aliases_trimmed_and_deduplicated() -> None:
    assert ProductCreate(name="Coke", aliases=[" Coke ", "coke", "", "कोक", "coca  cola"]).aliases == [
        "Coke", "कोक", "coca cola",
    ]


def test_product_update_null_rules() -> None:
    assert ProductUpdate(selling_price=None).model_dump(exclude_unset=True) == {"selling_price": None}
    for field in ("name", "unit", "is_active", "aliases"):
        with pytest.raises(ValidationError):
            ProductUpdate(**{field: None})


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"action": "in", "quantity": "5"}, "purchase"),
        ({"action": "in", "quantity": "5", "reason": "return"}, "return"),
        ({"action": "out", "quantity": "1"}, "adjustment"),
        ({"action": "out", "quantity": "1", "reason": "damage"}, "damage"),
        ({"action": "count", "quantity": "0"}, None),
    ],
)
def test_stock_change_defaults(change: dict, reason: str | None) -> None:
    assert StockChange(**change).reason == reason


@pytest.mark.parametrize(
    "change",
    [
        {"action": "in", "quantity": "0"},
        {"action": "in", "quantity": "-1"},
        {"action": "in", "quantity": "1", "reason": "damage"},
        {"action": "out", "quantity": "1", "reason": "purchase"},
        {"action": "out", "quantity": "1", "unit_cost": "5"},
        {"action": "count", "quantity": "3", "reason": "damage"},
        {"action": "in", "quantity": "1", "reason": "sale"},  # reserved for bookkeeping
        {"action": "move", "quantity": "1"},
    ],
)
def test_stock_change_rejects(change: dict) -> None:
    with pytest.raises(ValidationError):
        StockChange(**change)


def test_decimals_serialise_as_strings() -> None:
    fields = dict.fromkeys(ProductOut.model_fields)
    fields.update(
        id="00000000-0000-0000-0000-000000000001", category_id=None, category_name=None, name="Rice", name_ne=None,
        aliases=[], unit="kg", selling_price=Decimal("185.50"), purchase_price=None, low_stock_threshold=None,
        effective_low_stock_threshold=Decimal("5.000"), track_stock=True, is_active=True,
        quantity_on_hand=Decimal("2.500"), is_low_stock=True, last_movement_at=None,
        created_at="2026-12-12T00:00:00Z", updated_at="2026-12-12T00:00:00Z",
    )
    dumped = ProductOut(**fields).model_dump(mode="json")
    assert dumped["quantity_on_hand"] == "2.500" and dumped["selling_price"] == "185.50"


@pytest.mark.parametrize(
    ("message", "status", "code"),
    [
        ('duplicate key value violates unique constraint "products_active_name_idx"', 409, "duplicate_name"),
        ('insert or update on table "products" violates foreign key constraint '
         '"products_business_id_category_id_fkey"', 422, "category_not_found"),
        ("<class 'asyncpg.exceptions.RaiseError'>: product_not_found", 404, "product_not_found"),
        ("<class 'asyncpg.exceptions.RaiseError'>: stock_not_tracked", 409, "stock_not_tracked"),
        ("<class 'asyncpg.exceptions.RaiseError'>: invalid_movement", 422, "invalid_movement"),
    ],
)
def test_inventory_db_errors_map(message: str, status: int, code: str) -> None:
    mapped = http_error_from_db(db_error(message))
    assert mapped is not None and mapped.status_code == status and mapped.detail["code"] == code
