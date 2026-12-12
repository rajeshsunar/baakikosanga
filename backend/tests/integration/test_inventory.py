"""Phase 3 exit criteria against a REAL Supabase project.

  * After any sequence of movements, inventory.quantity_on_hand equals the
    sum of the ledger — including concurrent movements.
  * A product with history cannot be hard-deleted; it deactivates instead.
  * Weighted quantities (2.5 kg) store and display exactly.
Plus: owner-only changes, cost prices hidden from staff, the ledger is
append-only, and one business can't see or touch another's stock.

Setup: tests/integration/support.py.
"""

import asyncio
import json
import random
import uuid
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from tests.integration.support import SupabaseUser, _raw_dsn, as_user, requires_supabase

pytestmark = requires_supabase


@pytest.fixture(scope="module")
def shop(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> dict[str, Any]:
    """Business A with an active staff member."""
    a = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    added = client.post(f"{url}/members", json={"email": users["staff_c"].email}, headers=a.headers)
    assert added.status_code == 201, added.text
    return {"url": url, "owner": a, "staff": users["staff_c"]}


def _product(client: TestClient, shop: dict[str, Any], **fields: Any) -> dict[str, Any]:
    response = client.post(f"{shop['url']}/products", json=fields, headers=shop["owner"].headers)
    assert response.status_code == 201, response.text
    return response.json()


def _stock(client: TestClient, shop: dict[str, Any], product_id: str, **change: Any) -> Any:
    return client.post(f"{shop['url']}/products/{product_id}/stock", json=change, headers=shop["owner"].headers)


def _ledger(user: SupabaseUser, product_id: str) -> tuple[Decimal, Decimal]:
    """(cached quantity_on_hand, SUM of movements) read directly in Postgres."""
    row = as_user(
        user,
        "select i.quantity_on_hand, coalesce((select sum(quantity_delta) from public.stock_movements m "
        "where m.product_id = i.product_id), 0) as ledger from public.inventory i where i.product_id = $1",
        uuid.UUID(product_id),
    )[0]
    return row["quantity_on_hand"], row["ledger"]


# ── exactness & the ledger ──────────────────────────────────────────


def test_weighted_quantities_are_exact(client: TestClient, shop: dict[str, Any]) -> None:
    rice = _product(client, shop, name="Basmati Rice", name_ne="बासमती चामल", unit="kg",
                    selling_price="185.50", purchase_price="160", opening_stock="2.5")
    assert Decimal(rice["quantity_on_hand"]) == Decimal("2.5")
    assert rice["purchase_price"] == "160.00" and rice["selling_price"] == "185.50"

    after = _stock(client, shop, rice["id"], action="out", quantity="0.75", reason="damage").json()
    assert after["quantity_on_hand"] == "1.750"  # a decimal string, never 1.7499999

    for value in ("0.1", "0.2"):
        after = _stock(client, shop, rice["id"], action="in", quantity=value).json()
    assert after["quantity_on_hand"] == "2.050"
    # More than 3 decimal places is rejected rather than silently rounded.
    assert _stock(client, shop, rice["id"], action="in", quantity="0.0005").status_code == 422


def test_ledger_always_matches_inventory(client: TestClient, shop: dict[str, Any]) -> None:
    sugar = _product(client, shop, name="Sugar", unit="kg", opening_stock="10")
    expected = Decimal("10")
    rng = random.Random(20261212)  # fixed seed: reproducible sequence

    for _ in range(25):
        action = rng.choice(["in", "out", "count"])
        quantity = Decimal(rng.randint(0, 9000)) / 1000  # 0.000 – 9.000 kg
        if action != "count" and quantity == 0:
            quantity = Decimal("0.001")
        response = _stock(client, shop, sugar["id"], action=action, quantity=str(quantity))
        assert response.status_code == 200, response.text
        expected = quantity if action == "count" else expected + (quantity if action == "in" else -quantity)

        assert Decimal(response.json()["quantity_on_hand"]) == expected
        cached, ledger = _ledger(shop["owner"], sugar["id"])
        assert cached == ledger == expected

    # Going below zero is allowed (Q7) and still reconciles.
    response = _stock(client, shop, sugar["id"], action="out", quantity=str(expected + 3))
    assert Decimal(response.json()["quantity_on_hand"]) == Decimal(-3)
    assert _ledger(shop["owner"], sugar["id"]) == (Decimal(-3), Decimal(-3))


def test_concurrent_movements_are_not_lost(client: TestClient, shop: dict[str, Any]) -> None:
    """8 connections × 3 movements of +1 at the same time → exactly +24.
    (The Supabase session pooler caps clients at 15, so 8 at once.)"""
    noodles = _product(client, shop, name="Wai Wai", unit="packet")
    claims = json.dumps(shop["owner"].claims)

    async def worker() -> None:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            for _ in range(3):
                async with connection.transaction():
                    await connection.execute("select set_config('request.jwt.claims', $1, true)", claims)
                    await connection.execute("set local role authenticated")
                    await connection.execute(
                        "select public.record_stock_movement($1, 1, 'purchase')", uuid.UUID(noodles["id"])
                    )
        finally:
            await connection.close()

    async def run() -> None:
        await asyncio.gather(*(worker() for _ in range(8)))

    asyncio.run(run())
    assert _ledger(shop["owner"], noodles["id"]) == (Decimal(24), Decimal(24))


def test_stock_count_books_the_difference(client: TestClient, shop: dict[str, Any]) -> None:
    oil = _product(client, shop, name="Sunflower Oil", unit="ltr", opening_stock="12")
    assert _stock(client, shop, oil["id"], action="count", quantity="9.5").json()["quantity_on_hand"] == "9.500"
    # Counting the same number again records nothing.
    _stock(client, shop, oil["id"], action="count", quantity="9.5")

    history = client.get(f"{shop['url']}/products/{oil['id']}/movements", headers=shop["owner"].headers).json()
    assert [(m["reason"], m["quantity_delta"]) for m in history] == [("adjustment", "-2.500"), ("opening", "12.000")]
    assert history[0]["created_by_name"]


def test_invalid_stock_changes(client: TestClient, shop: dict[str, Any]) -> None:
    service = _product(client, shop, name="Mobile recharge service", unit="service", track_stock=False)
    assert _stock(client, shop, service["id"], action="in", quantity="1").status_code == 409

    biscuit = _product(client, shop, name="Biscuit", unit="packet")
    assert _stock(client, shop, biscuit["id"], action="in", quantity="0").status_code == 422
    assert _stock(client, shop, biscuit["id"], action="in", quantity="-2").status_code == 422
    assert _stock(client, shop, biscuit["id"], action="out", quantity="1", reason="purchase").status_code == 422
    # 'sale' is reserved for bookkeeping (Phase 4), even via the DB function.
    with pytest.raises(asyncpg.RaiseError, match="invalid_movement"):
        as_user(shop["owner"], "select public.record_stock_movement($1, -1, 'sale')", uuid.UUID(biscuit["id"]))

    client.patch(f"{shop['url']}/products/{biscuit['id']}", json={"is_active": False}, headers=shop["owner"].headers)
    assert _stock(client, shop, biscuit["id"], action="in", quantity="1").status_code == 409


def test_ledger_is_append_only(client: TestClient, shop: dict[str, Any]) -> None:
    salt = _product(client, shop, name="Salt", unit="packet", opening_stock="4")
    owner, pid = shop["owner"], uuid.UUID(salt["id"])
    for sql in (
        "update public.stock_movements set quantity_delta = 400 where product_id = $1",
        "delete from public.stock_movements where product_id = $1",
        "update public.inventory set quantity_on_hand = 400 where product_id = $1",
        "insert into public.stock_movements (business_id, product_id, quantity_delta, reason, created_by) "
        "select business_id, id, 400, 'purchase', created_by from public.products where id = $1",
    ):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            as_user(owner, sql, pid)
    assert _ledger(owner, salt["id"]) == (Decimal(4), Decimal(4))


# ── delete vs deactivate ────────────────────────────────────────────


def test_product_with_history_is_deactivated_not_deleted(client: TestClient, shop: dict[str, Any]) -> None:
    headers = shop["owner"].headers
    fresh = _product(client, shop, name="Typo product")
    response = client.delete(f"{shop['url']}/products/{fresh['id']}", headers=headers)
    assert response.json() == {"result": "deleted", "product": None}
    assert client.get(f"{shop['url']}/products/{fresh['id']}", headers=headers).status_code == 404

    dal = _product(client, shop, name="Masoor Dal", unit="kg", opening_stock="5")
    response = client.delete(f"{shop['url']}/products/{dal['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json()["result"] == "deactivated" and response.json()["product"]["is_active"] is False

    # Even directly in Postgres, the owner can't delete it.
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        as_user(shop["owner"], "delete from public.products where id = $1", uuid.UUID(dal["id"]))

    # Hidden from the default list, kept in history, name reusable.
    active = client.get(f"{shop['url']}/products", headers=headers).json()
    assert dal["id"] not in {p["id"] for p in active}
    inactive = client.get(f"{shop['url']}/products", params={"status": "inactive"}, headers=headers).json()
    assert dal["id"] in {p["id"] for p in inactive}
    assert len(client.get(f"{shop['url']}/products/{dal['id']}/movements", headers=headers).json()) == 1
    _product(client, shop, name="masoor dal ")

    # Reactivating now clashes with the new product's name.
    clash = client.patch(f"{shop['url']}/products/{dal['id']}", json={"is_active": True}, headers=headers)
    assert clash.status_code == 409 and clash.json()["detail"]["code"] == "duplicate_name"


# ── search, categories, low stock, dashboard ────────────────────────


def test_search_and_categories(client: TestClient, shop: dict[str, Any]) -> None:
    headers = shop["owner"].headers
    drinks = client.post(f"{shop['url']}/categories", json={"name": "Drinks", "name_ne": "पेय"}, headers=headers)
    assert drinks.status_code == 201
    assert client.post(f"{shop['url']}/categories", json={"name": " drinks"}, headers=headers).status_code == 409
    category_id = drinks.json()["id"]

    coke = _product(client, shop, name="Coca-Cola 500ml", aliases=["Coke", "कोक", "coke "], category_id=category_id)
    assert coke["aliases"] == ["Coke", "कोक"] and coke["category_name"] == "Drinks"

    def search(**params: Any) -> set[str]:
        return {p["name"] for p in client.get(f"{shop['url']}/products", params=params, headers=headers).json()}

    assert "Coca-Cola 500ml" in search(q="कोक")
    assert "Coca-Cola 500ml" in search(q="COKE")
    assert search(q="%") == set()  # wildcards are literal
    assert search(category_id=category_id) == {"Coca-Cola 500ml"}

    # Deleting the category keeps the product, uncategorised.
    assert client.delete(f"{shop['url']}/categories/{category_id}", headers=headers).status_code == 204
    assert client.get(f"{shop['url']}/products/{coke['id']}", headers=headers).json()["category_id"] is None


def test_low_stock_and_dashboard(client: TestClient, shop: dict[str, Any], businesses: dict[str, str]) -> None:
    headers = shop["owner"].headers
    # Business default threshold is 5.
    _product(client, shop, name="Matches", unit="box", opening_stock="5", purchase_price="2")
    _product(client, shop, name="Candles", unit="pcs", opening_stock="30", low_stock_threshold="40", purchase_price="10")
    _product(client, shop, name="Soap", unit="pcs", opening_stock="50", purchase_price="45.50")

    low = {p["name"] for p in client.get(f"{shop['url']}/products", params={"low_stock": True}, headers=headers).json()}
    assert {"Matches", "Candles"} <= low and "Soap" not in low

    board = client.get(f"{shop['url']}/dashboard", headers=headers).json()["stock"]
    expected_value = as_user(
        shop["owner"],
        "select coalesce(sum(round(i.quantity_on_hand * p.purchase_price, 2)), 0)::text as v "
        "from public.products p join public.inventory i on i.product_id = p.id "
        "where p.business_id = $1 and p.is_active and p.track_stock and i.quantity_on_hand > 0",
        uuid.UUID(businesses["owner_a"]),
    )[0]["v"]
    assert Decimal(board["stock_value"]) == Decimal(expected_value)
    assert board["low_stock_count"] >= 2 and len(board["low_stock"]) <= 5
    assert board["out_of_stock_count"] >= 1  # Sugar went to −3 earlier


# ── staff & isolation ───────────────────────────────────────────────


def test_staff_can_view_but_not_change(client: TestClient, shop: dict[str, Any]) -> None:
    staff = shop["staff"].headers
    products = client.get(f"{shop['url']}/products", headers=staff).json()
    assert products and all(p["purchase_price"] is None for p in products)
    assert client.get(f"{shop['url']}/dashboard", headers=staff).json()["stock"]["stock_value"] is None

    pid = products[0]["id"]
    assert client.post(f"{shop['url']}/products", json={"name": "Staff item"}, headers=staff).status_code == 403
    assert client.patch(f"{shop['url']}/products/{pid}", json={"selling_price": "1"}, headers=staff).status_code == 403
    assert client.delete(f"{shop['url']}/products/{pid}", headers=staff).status_code == 403
    assert client.post(f"{shop['url']}/products/{pid}/stock", json={"action": "in", "quantity": "1"},
                       headers=staff).status_code == 403
    with pytest.raises(asyncpg.RaiseError, match="forbidden"):
        as_user(shop["staff"], "select public.record_stock_movement($1, 1, 'purchase')", uuid.UUID(pid))
    assert as_user(shop["staff"], "update public.products set selling_price = 1 where id = $1 returning id",
                   uuid.UUID(pid)) == []


def test_other_business_cannot_see_or_touch_stock(
    client: TestClient, shop: dict[str, Any], users: dict[str, SupabaseUser], businesses: dict[str, str]
) -> None:
    b = users["owner_b"]
    target = _product(client, shop, name="Secret stock", opening_stock="7", purchase_price="99")
    pid = target["id"]
    b_url = f"/businesses/{businesses['owner_b']}"

    # Through A's URLs: B isn't a member → 404 for everything.
    for method, suffix, body in (
        ("GET", "/products", None),
        ("GET", f"/products/{pid}", None),
        ("GET", f"/products/{pid}/movements", None),
        ("GET", "/dashboard", None),
        ("POST", f"/products/{pid}/stock", {"action": "out", "quantity": "7"}),
        ("DELETE", f"/products/{pid}", None),
    ):
        assert client.request(method, f"{shop['url']}{suffix}", json=body, headers=b.headers).status_code == 404

    # Through B's own URLs with A's product id: still not found.
    assert client.get(f"{b_url}/products/{pid}", headers=b.headers).status_code == 404
    assert client.post(f"{b_url}/products/{pid}/stock", json={"action": "in", "quantity": "1"},
                       headers=b.headers).status_code == 404

    # A's category can't be attached to B's product.
    a_category = client.post(f"{shop['url']}/categories", json={"name": "A only"}, headers=shop["owner"].headers).json()
    response = client.post(f"{b_url}/products", json={"name": "Sneaky", "category_id": a_category["id"]}, headers=b.headers)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "category_not_found"

    # Directly in Postgres: invisible, and the stock function refuses.
    for table in ("products", "inventory", "stock_movements", "product_categories"):
        rows = as_user(b, f"select business_id::text from public.{table}")
        assert {row["business_id"] for row in rows} <= {businesses["owner_b"]}, table
    with pytest.raises(asyncpg.RaiseError, match="product_not_found"):
        as_user(b, "select public.record_stock_movement($1, -7, 'damage')", uuid.UUID(pid))

    assert _ledger(shop["owner"], pid) == (Decimal(7), Decimal(7))
