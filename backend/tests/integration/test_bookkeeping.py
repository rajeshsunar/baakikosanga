"""Phase 4 exit criteria against a REAL Supabase project.

  * The same request sent twice with the same Idempotency-Key creates ONE
    record — sequentially and concurrently.
  * Summaries match hand-calculated totals on a fixed data set, including a
    sale at 23:50 Nepal time landing on the correct day.
  * Money is exact (0.10 + 0.20 = 0.30); no floats (see test_bookkeeping_schemas).
  * Voided rows disappear from every total and appear in the audit log.
Plus: stock moves with sales and purchases, the ledger can't be edited,
staff permissions, and one business can't see or touch another's records.

Setup: tests/integration/support.py.
"""

import asyncio
import json
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.core.bs_calendar import NEPAL_TZ, to_ad
from tests.integration.support import SupabaseUser, _raw_dsn, as_user, requires_supabase

pytestmark = requires_supabase


@pytest.fixture(scope="module")
def shop(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> dict[str, Any]:
    """Business A with an active staff member."""
    a = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    added = client.post(f"{url}/members", json={"email": users["staff_c"].email}, headers=a.headers)
    assert added.status_code == 201, added.text
    return {"url": url, "owner": a, "staff": users["staff_c"], "business_id": businesses["owner_a"]}


def _product(client: TestClient, shop: dict[str, Any], **fields: Any) -> dict[str, Any]:
    response = client.post(f"{shop['url']}/products", json=fields, headers=shop["owner"].headers)
    assert response.status_code == 201, response.text
    return response.json()


def _post(
    client: TestClient, shop: dict[str, Any], user: SupabaseUser | None = None, key: str | None = None, **body: Any
) -> Any:
    headers = (user or shop["owner"]).headers | {"Idempotency-Key": key or str(uuid.uuid4())}
    return client.post(f"{shop['url']}/transactions", json=body, headers=headers)


def _record(client: TestClient, shop: dict[str, Any], **body: Any) -> dict[str, Any]:
    response = _post(client, shop, **body)
    assert response.status_code == 201, response.text
    return response.json()


def _on_hand(client: TestClient, shop: dict[str, Any], product_id: str) -> Decimal:
    return Decimal(client.get(f"{shop['url']}/products/{product_id}", headers=shop["owner"].headers).json()[
        "quantity_on_hand"
    ])


def _nepal(day: date, hh: int, mm: int) -> str:
    return datetime.combine(day, time(hh, mm), NEPAL_TZ).isoformat()


# ── recording ───────────────────────────────────────────────────────


def test_sale_computes_totals_and_moves_stock(client: TestClient, shop: dict[str, Any]) -> None:
    coke = _product(client, shop, name="Coke 500ml", unit="pcs", selling_price="60", purchase_price="45",
                    opening_stock="10")
    sale = _record(client, shop, type="sale", payment_method="qr_wallet", party_name="Ram",
                   items=[{"product_id": coke["id"], "quantity": "3"},
                          {"name": "Tea", "quantity": "2", "unit_price": "25"}])

    # Totals come from the server: 3 × 60 + 2 × 25.
    assert sale["total_amount"] == "230.00" and sale["status"] == "posted"
    assert [(i["product_name"], i["line_total"], i["unit_cost_at_time"]) for i in sale["items"]] == [
        ("Coke 500ml", "180.00", "45.00"), ("Tea", "50.00", None),
    ]
    assert sale["description"] == "Coke 500ml × 3, Tea × 2"
    assert _on_hand(client, shop, coke["id"]) == Decimal("7")

    # The stock movement is linked to the sale.
    moves = as_user(shop["owner"], "select reason, quantity_delta, transaction_id from public.stock_movements "
                                   "where product_id = $1 and reason = 'sale'", uuid.UUID(coke["id"]))
    assert [(m["reason"], m["quantity_delta"], str(m["transaction_id"])) for m in moves] == [
        ("sale", Decimal("-3.000"), sale["id"])
    ]


def test_purchase_adds_stock_and_updates_cost(client: TestClient, shop: dict[str, Any]) -> None:
    oil = _product(client, shop, name="Sunflower Oil", unit="ltr", selling_price="320", purchase_price="280")
    purchase = _record(client, shop, type="purchase", party_name="Wholesaler",
                       items=[{"product_id": oil["id"], "quantity": "12", "unit_price": "290"}])
    assert purchase["total_amount"] == "3480.00"
    after = client.get(f"{shop['url']}/products/{oil['id']}", headers=shop["owner"].headers).json()
    assert after["quantity_on_hand"] == "12.000" and after["purchase_price"] == "290.00"


def test_money_is_exact(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _record(client, shop, type="sale", items=[
        {"name": "Candy", "quantity": "1", "unit_price": "0.10"},
        {"name": "Candy", "quantity": "1", "unit_price": "0.20"},
    ])
    assert sale["total_amount"] == "0.30"
    # Half-up rounding of a weighted line: 0.333 kg × 1.50 = 0.4995 → 0.50.
    weighed = _record(client, shop, type="sale", items=[{"name": "Chili", "unit": "kg", "quantity": "0.333",
                                                         "unit_price": "1.50"}])
    assert weighed["total_amount"] == "0.50"


def test_price_and_product_rules(client: TestClient, shop: dict[str, Any]) -> None:
    unpriced = _product(client, shop, name="Mystery Item")
    response = _post(client, shop, type="sale", items=[{"product_id": unpriced["id"], "quantity": "1"}])
    assert response.status_code == 422 and response.json()["detail"]["code"] == "price_required"
    # An explicit price works.
    assert _post(client, shop, type="sale",
                 items=[{"product_id": unpriced["id"], "quantity": "1", "unit_price": "10"}]).status_code == 201

    old = _product(client, shop, name="Old Stock", selling_price="5")
    client.patch(f"{shop['url']}/products/{old['id']}", json={"is_active": False}, headers=shop["owner"].headers)
    response = _post(client, shop, type="sale", items=[{"product_id": old["id"], "quantity": "1"}])
    assert response.status_code == 409 and response.json()["detail"]["code"] == "product_inactive"

    missing = _post(client, shop, type="sale", items=[{"product_id": str(uuid.uuid4()), "quantity": "1"}])
    assert missing.status_code == 404
    # No Idempotency-Key → rejected before anything is written.
    no_key = client.post(f"{shop['url']}/transactions", json={"type": "expense", "amount": "1"},
                         headers=shop["owner"].headers)
    assert no_key.status_code == 422


def test_product_with_sales_is_deactivated_not_deleted(client: TestClient, shop: dict[str, Any]) -> None:
    # Untracked: a sale leaves no stock movement, but the sale line is history.
    momo = _product(client, shop, name="Momo Plate", unit="plate", selling_price="150", track_stock=False)
    _record(client, shop, type="sale", items=[{"product_id": momo["id"], "quantity": "2"}])
    deleted = client.delete(f"{shop['url']}/products/{momo['id']}", headers=shop["owner"].headers)
    assert deleted.status_code == 200 and deleted.json()["result"] == "deactivated"


# ── duplicate protection ────────────────────────────────────────────


def test_same_idempotency_key_records_once(client: TestClient, shop: dict[str, Any]) -> None:
    soap = _product(client, shop, name="Soap", selling_price="40", opening_stock="20")
    key = str(uuid.uuid4())
    body = {"type": "sale", "items": [{"product_id": soap["id"], "quantity": "2"}]}
    first = _post(client, shop, key=key, **body)
    retry = _post(client, shop, key=key, **body)
    assert first.status_code == retry.status_code == 201
    assert first.json()["id"] == retry.json()["id"]
    assert _on_hand(client, shop, soap["id"]) == Decimal("18")  # stock moved once
    rows = as_user(shop["owner"], "select count(*) from public.transaction_items where product_id = $1",
                   uuid.UUID(soap["id"]))
    assert rows[0]["count"] == 1

    # Same key, different request → refused, nothing written.
    changed = _post(client, shop, key=key, type="sale", items=[{"product_id": soap["id"], "quantity": "3"}])
    assert changed.status_code == 422 and changed.json()["detail"]["code"] == "idempotency_conflict"
    assert _on_hand(client, shop, soap["id"]) == Decimal("18")

    # Another user's identical key is a separate request.
    staff_sale = _post(client, shop, user=shop["staff"], key=key, **body)
    assert staff_sale.status_code == 201 and staff_sale.json()["id"] != first.json()["id"]


def test_concurrent_retries_record_once(client: TestClient, shop: dict[str, Any]) -> None:
    """A flaky connection fires the same save several times at once."""
    salt = _product(client, shop, name="Salt", selling_price="25", opening_stock="50")
    key = uuid.uuid4()
    items = json.dumps([{"product_id": salt["id"], "quantity": "1", "unit_price": None, "name": None, "unit": None}])
    owner = shop["owner"]

    async def attempt() -> uuid.UUID:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            async with connection.transaction():
                await connection.execute("select set_config('request.jwt.claims', $1, true)", json.dumps(owner.claims))
                await connection.execute("set local role authenticated")
                return await connection.fetchval(
                    "select public.record_transaction($1, 'sale', $2::jsonb, null, null, 'cash', null, null, null,"
                    " 'manual', $3, 'same-hash')",
                    uuid.UUID(shop["business_id"]), items, key,
                )
        finally:
            await connection.close()

    async def run() -> list[uuid.UUID]:
        return await asyncio.gather(*(attempt() for _ in range(6)))

    ids = asyncio.run(run())
    assert len(set(ids)) == 1
    assert _on_hand(client, shop, salt["id"]) == Decimal("49")


# ── summaries on a fixed data set ───────────────────────────────────


def test_summaries_match_hand_calculation(client: TestClient, shop: dict[str, Any]) -> None:
    """All dated in Kartik 2083 BS, so nothing else in this module lands there.

    Day D = 10 Kartik 2083. Recorded in this order (costs are taken when a
    sale is recorded):
      purchase  D 09:00  Pepsi 24 × 45 = 1080.00   (Pepsi cost 40 → 45)
      expense   D 10:00  rent 500.00
      income    D 11:00  commission 150.00
      sale      D 12:00  Candy 0.10 + 0.20 (free text, no cost)     = 0.30
      sale      D 23:50  Pepsi 5 × 60 = 300.00, cost 5 × 45 = 225.00
      sale      D+1 00:10  Rice 2.5 × 185.50 = 463.75, cost 2.5 × 160 = 400.00
      sale      D 15:00  1000.00 — then VOIDED
    23:50 and 00:10 Nepal time are 18:05 and 18:25 UTC on the SAME UTC day,
    so a UTC-day bug would merge them.
    """
    d = to_ad(2083, 7, 10)
    pepsi = _product(client, shop, name="Pepsi", selling_price="60", purchase_price="40")
    rice = _product(client, shop, name="Rice", unit="kg", selling_price="185.50", purchase_price="160",
                    opening_stock="10")

    _record(client, shop, type="purchase", occurred_at=_nepal(d, 9, 0),
            items=[{"product_id": pepsi["id"], "quantity": "24", "unit_price": "45"}])
    _record(client, shop, type="expense", category="rent", amount="500", occurred_at=_nepal(d, 10, 0))
    _record(client, shop, type="income", category="commission", amount="150", occurred_at=_nepal(d, 11, 0))
    _record(client, shop, type="sale", occurred_at=_nepal(d, 12, 0), items=[
        {"name": "Candy", "quantity": "1", "unit_price": "0.10"},
        {"name": "Candy", "quantity": "1", "unit_price": "0.20"},
    ])
    late = _record(client, shop, type="sale", occurred_at=_nepal(d, 23, 50),
                   items=[{"product_id": pepsi["id"], "quantity": "5"}])
    early = _record(client, shop, type="sale", occurred_at=_nepal(d + timedelta(days=1), 0, 10),
                    items=[{"product_id": rice["id"], "quantity": "2.5"}])
    big = _record(client, shop, type="sale", occurred_at=_nepal(d, 15, 0),
                  items=[{"name": "Wrong entry", "quantity": "1", "unit_price": "1000"}])
    assert late["occurred_bs"] == "2083-07-10" and early["occurred_bs"] == "2083-07-11"
    voided = client.post(f"{shop['url']}/transactions/{big['id']}/void", json={"reason": "typed wrong amount"},
                         headers=shop["owner"].headers)
    assert voided.status_code == 200, voided.text

    owner = shop["owner"].headers
    day = client.get(f"{shop['url']}/summary", params={"period": "day", "date": d.isoformat()}, headers=owner).json()
    assert {k: day[k] for k in ("sales", "income", "expenses", "purchases", "cost_of_goods_sold", "profit",
                                "money_in", "money_out", "unpriced_sale_lines", "transaction_count")} == {
        "sales": "300.30", "income": "150.00", "expenses": "500.00", "purchases": "1080.00",
        "cost_of_goods_sold": "225.00",
        "profit": "-274.70",  # 300.30 − 225.00 + 150.00 − 500.00
        "money_in": "450.30", "money_out": "1580.00", "unpriced_sale_lines": 2, "transaction_count": 5,
    }
    assert (day["bs_year"], day["bs_month"], day["bs_day"]) == (2083, 7, 10)

    next_day = client.get(f"{shop['url']}/summary", params={"date": (d + timedelta(days=1)).isoformat()},
                          headers=owner).json()
    assert (next_day["sales"], next_day["cost_of_goods_sold"], next_day["profit"]) == ("463.75", "400.00", "63.75")

    month = client.get(f"{shop['url']}/summary", params={"period": "month", "bs_year": 2083, "bs_month": 7},
                       headers=owner).json()
    assert (month["start_date"], month["end_date"]) == (to_ad(2083, 7, 1).isoformat(), to_ad(2083, 7, 30).isoformat())
    assert (month["sales"], month["cost_of_goods_sold"], month["profit"]) == ("764.05", "625.00", "-210.95")
    by_day = {x["bs_date"]: x["sales"] for x in month["days"] if x["sales"] != "0.00"}
    assert by_day == {"2083-07-10": "300.30", "2083-07-11": "463.75"}
    assert len(month["days"]) == 30

    # Staff see sales, income and expenses — never purchases, cost or profit.
    staff_day = client.get(f"{shop['url']}/summary", params={"date": d.isoformat()},
                           headers=shop["staff"].headers).json()
    assert staff_day["sales"] == "300.30" and staff_day["expenses"] == "500.00"
    assert all(staff_day[k] is None for k in ("purchases", "cost_of_goods_sold", "profit", "money_out"))

    bad = client.get(f"{shop['url']}/summary", params={"period": "month", "bs_year": 2099, "bs_month": 1},
                     headers=owner)
    assert bad.status_code == 422


# ── voiding & the append-only ledger ────────────────────────────────


def test_void_reverses_stock_and_is_audited(client: TestClient, shop: dict[str, Any]) -> None:
    biscuit = _product(client, shop, name="Biscuit", selling_price="20", opening_stock="30")
    sale = _record(client, shop, type="sale", items=[{"product_id": biscuit["id"], "quantity": "4"}])
    assert _on_hand(client, shop, biscuit["id"]) == Decimal("26")

    url = f"{shop['url']}/transactions/{sale['id']}/void"
    assert client.post(url, json={"reason": "  "}, headers=shop["owner"].headers).status_code == 422
    voided = client.post(url, json={"reason": "customer returned"}, headers=shop["owner"].headers)
    assert voided.status_code == 200
    body = voided.json()
    assert body["status"] == "voided" and body["void_reason"] == "customer returned" and body["voided_by_name"]
    assert _on_hand(client, shop, biscuit["id"]) == Decimal("30")

    again = client.post(url, json={"reason": "twice"}, headers=shop["owner"].headers)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "already_voided"

    audit = as_user(shop["owner"], "select action from public.audit_log where entity_id = $1 order by created_at",
                    uuid.UUID(sale["id"]))
    assert [row["action"] for row in audit] == ["create", "void"]
    # Still listed — struck through in the app — under the voided filter.
    voided_list = client.get(f"{shop['url']}/transactions", params={"status": "voided"},
                             headers=shop["owner"].headers).json()["items"]
    assert sale["id"] in [t["id"] for t in voided_list]


def test_ledger_cannot_be_edited(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _record(client, shop, type="expense", category="transport", amount="200")
    tx_id = uuid.UUID(sale["id"])

    # App role: no UPDATE / DELETE / INSERT grants at all.
    for sql in ("update public.transactions set total_amount = 1 where id = $1",
                "delete from public.transactions where id = $1",
                "update public.transaction_items set unit_price = 1 where transaction_id = $1"):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            as_user(shop["owner"], sql, tx_id)

    # Even the database owner can't rewrite history — the trigger refuses.
    async def as_admin() -> None:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            await connection.execute("update public.transactions set total_amount = 1 where id = $1", tx_id)
        finally:
            await connection.close()

    with pytest.raises(asyncpg.RaiseError, match="ledger_append_only"):
        asyncio.run(as_admin())


# ── roles & isolation ───────────────────────────────────────────────


def test_staff_permissions(client: TestClient, shop: dict[str, Any]) -> None:
    staff = shop["staff"]
    pen = _product(client, shop, name="Pen", selling_price="15", purchase_price="10", opening_stock="10")

    sale = _post(client, shop, user=staff, type="sale", items=[{"product_id": pen["id"], "quantity": "1"}])
    assert sale.status_code == 201
    assert sale.json()["items"][0]["unit_cost_at_time"] is None  # cost hidden from staff
    assert _post(client, shop, user=staff, type="expense", category="transport", amount="50").status_code == 201

    assert _post(client, shop, user=staff, type="purchase",
                 items=[{"product_id": pen["id"], "quantity": "5", "unit_price": "10"}]).status_code == 403
    assert _post(client, shop, user=staff, type="income", category="other", amount="10").status_code == 403
    assert client.post(f"{shop['url']}/transactions/{sale.json()['id']}/void", json={"reason": "x"},
                       headers=staff.headers).status_code == 403

    # Purchases are invisible to staff — in the API and directly in Postgres.
    purchase = _record(client, shop, type="purchase", items=[{"product_id": pen["id"], "quantity": "5"}])
    assert client.get(f"{shop['url']}/transactions/{purchase['id']}", headers=staff.headers).status_code == 404
    listed = client.get(f"{shop['url']}/transactions", params={"limit": 100}, headers=staff.headers).json()["items"]
    assert listed and all(t["type"] != "purchase" for t in listed)
    assert as_user(staff, "select count(*) from public.transactions where type = 'purchase'")[0]["count"] == 0
    assert as_user(staff, "select count(*) from public.transaction_items where transaction_id = $1",
                   uuid.UUID(purchase["id"]))[0]["count"] == 0


def test_other_business_cannot_see_or_touch(
    client: TestClient, shop: dict[str, Any], users: dict[str, SupabaseUser], businesses: dict[str, str]
) -> None:
    item = _product(client, shop, name="Notebook", selling_price="80", opening_stock="5")
    sale = _record(client, shop, type="sale", items=[{"product_id": item["id"], "quantity": "1"}])
    b = users["owner_b"]
    a_url, b_url = shop["url"], f"/businesses/{businesses['owner_b']}"
    key = {"Idempotency-Key": str(uuid.uuid4())}

    assert client.get(f"{a_url}/transactions", headers=b.headers).status_code == 404
    assert client.get(f"{a_url}/summary", headers=b.headers).status_code == 404
    assert client.get(f"{b_url}/transactions/{sale['id']}", headers=b.headers).status_code == 404
    assert client.post(f"{b_url}/transactions/{sale['id']}/void", json={"reason": "x"},
                       headers=b.headers).status_code == 404
    # Selling A's product from B's business: not found, and A's stock untouched.
    cross = client.post(f"{b_url}/transactions", json={"type": "sale", "items": [{"product_id": item["id"],
                        "quantity": "1"}]}, headers=b.headers | key)
    assert cross.status_code == 404
    assert _on_hand(client, shop, item["id"]) == Decimal("4")
    # Directly in Postgres, B sees none of A's rows and can't void them.
    assert as_user(b, "select count(*) from public.transactions where business_id = $1",
                   uuid.UUID(businesses["owner_a"]))[0]["count"] == 0
    with pytest.raises(asyncpg.RaiseError, match="transaction_not_found"):
        as_user(b, "select public.void_transaction($1, 'x')", uuid.UUID(sale["id"]))


def test_business_with_sales_can_still_be_deleted(client: TestClient, shop: dict[str, Any]) -> None:
    """Deleting a whole business removes its ledger too (checked, then rolled back)."""
    tea = _product(client, shop, name="Tea Packet", selling_price="90", opening_stock="3")
    _record(client, shop, type="sale", items=[{"product_id": tea["id"], "quantity": "1"}])

    async def delete_and_roll_back() -> str:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            transaction = connection.transaction()
            await transaction.start()
            try:
                return await connection.execute("delete from public.businesses where id = $1",
                                                uuid.UUID(shop["business_id"]))
            finally:
                await transaction.rollback()
        finally:
            await connection.close()

    assert asyncio.run(delete_and_roll_back()) == "DELETE 1"


# ── history & dashboard ─────────────────────────────────────────────


def test_history_pages_and_dashboard(client: TestClient, shop: dict[str, Any]) -> None:
    owner = shop["owner"].headers
    for amount in ("11", "12", "13"):
        _record(client, shop, type="expense", category="supplies", amount=amount)

    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"type": "expense", "limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get(f"{shop['url']}/transactions", params=params, headers=owner).json()
        seen += [t["id"] for t in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) >= 3  # no duplicates or gaps across pages
    assert client.get(f"{shop['url']}/transactions", params={"cursor": "junk"}, headers=owner).status_code == 422

    board = client.get(f"{shop['url']}/dashboard", headers=owner).json()
    assert set(board) == {"stock", "money", "credit"}
    assert len(board["money"]["recent"]) == 5 and board["money"]["today"]["period"] == "day"
    assert Decimal(board["money"]["today"]["expenses"]) >= Decimal("36")
    cash = board["money"]["today_profit_cash"]
    assert Decimal(cash["cash_out"]) == Decimal(cash["purchases"]) + Decimal(board["money"]["today"]["expenses"])
    assert Decimal(cash["operating_profit"]) == Decimal(board["money"]["today"]["profit"])
