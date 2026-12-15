"""Phase 5 exit criteria against a REAL Supabase project.

  * 50 concurrent bill creations get 50 consecutive numbers: no gaps, no
    duplicates — even with rolled-back attempts mixed in.
  * No VAT field or calculation anywhere in a bill (also tests/test_bills.py).
  * PDFs render (or say clearly that the PDF engine isn't installed).
Plus: a bill copies its sale exactly (lines, discount, totals) and snapshots
the seller; bills can't be edited; cancel and void rules; staff permissions;
one business can't see or bill another's sales; the sale discount reaches
the summaries.

Setup: tests/integration/support.py.
"""

import asyncio
import json
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.core import bs_calendar
from tests.integration.support import SupabaseUser, _raw_dsn, as_user, requires_supabase

pytestmark = requires_supabase

SELLER_PAN = "301234567"


def _today() -> date:
    return datetime.now(bs_calendar.NEPAL_TZ).date()


def _fiscal_year(day: date) -> str:
    bs = bs_calendar.to_bs(day)
    start = bs.year if bs.month >= 4 else bs.year - 1
    return f"{start}/{(start + 1) % 100:02d}"


@pytest.fixture(scope="module")
def shop(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> dict[str, Any]:
    """Business A with a PAN, an address and an active staff member."""
    a = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    updated = client.patch(
        url,
        json={"pan_number": SELLER_PAN, "name_ne": "ए किराना पसल", "address": "Baneshwor, Kathmandu", "phone": "9814000000"},
        headers=a.headers,
    )
    assert updated.status_code == 200, updated.text
    added = client.post(f"{url}/members", json={"email": users["staff_c"].email}, headers=a.headers)
    assert added.status_code == 201, added.text
    product = client.post(
        f"{url}/products",
        json={"name": "Basmati Rice", "name_ne": "बासमती चामल", "unit": "kg", "selling_price": "150",
              "purchase_price": "120", "opening_stock": "500"},
        headers=a.headers,
    )
    assert product.status_code == 201, product.text
    return {
        "url": url,
        "owner": a,
        "staff": users["staff_c"],
        "other": users["owner_b"],
        "other_url": f"/businesses/{businesses['owner_b']}",
        "business_id": businesses["owner_a"],
        "rice": product.json()["id"],
    }


def _sale(client: TestClient, shop: dict[str, Any], user: SupabaseUser | None = None, key: str | None = None,
          **extra: Any) -> Any:
    body = {"type": "sale", "items": [{"product_id": shop["rice"], "quantity": "2"},
                                      {"name": "Delivery", "unit": "service", "quantity": "1", "unit_price": "50.50"}]}
    headers = (user or shop["owner"]).headers | {"Idempotency-Key": key or str(uuid.uuid4())}
    return client.post(f"{shop['url']}/transactions", json=body | extra, headers=headers)


def _new_sale(client: TestClient, shop: dict[str, Any], **extra: Any) -> dict[str, Any]:
    response = _sale(client, shop, **extra)
    assert response.status_code == 201, response.text
    return response.json()


def _bill(client: TestClient, shop: dict[str, Any], transaction_id: str, user: SupabaseUser | None = None,
          **customer: Any) -> Any:
    return client.post(f"{shop['url']}/bills", json={"transaction_id": transaction_id} | customer,
                       headers=(user or shop["owner"]).headers)


def _sequence(bill: dict[str, Any]) -> int:
    return int(bill["bill_number"].rsplit("-", 1)[1])


# ── issuing ─────────────────────────────────────────────────────────


def test_bill_needs_the_business_pan(client: TestClient, shop: dict[str, Any]) -> None:
    other = shop["other"]
    sale = client.post(
        f"{shop['other_url']}/transactions",
        json={"type": "sale", "items": [{"name": "Tea", "quantity": "1", "unit_price": "25"}]},
        headers=other.headers | {"Idempotency-Key": str(uuid.uuid4())},
    )
    assert sale.status_code == 201, sale.text
    response = client.post(f"{shop['other_url']}/bills", json={"transaction_id": sale.json()["id"]},
                           headers=other.headers)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "pan_required"


def test_bill_copies_the_sale_and_snapshots_the_seller(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _new_sale(client, shop, discount="0.50", party_name="Sita")
    response = _bill(client, shop, sale["id"], customer_pan="609876543", customer_phone="98 1111 1111",
                     customer_address="Lalitpur")
    assert response.status_code == 201, response.text
    bill = response.json()

    today = _today()
    assert bill["fiscal_year"] == _fiscal_year(today)
    assert re.fullmatch(rf"{re.escape(bill['fiscal_year'])}-\d{{6}}", bill["bill_number"])
    assert bill["bill_date"] == today.isoformat()
    assert bill["bill_date_bs"] == str(bs_calendar.to_bs(today))
    assert bill["status"] == "issued"
    # Seller snapshot from the business.
    assert (bill["seller_name"], bill["seller_name_ne"], bill["seller_pan"]) == ("A Kirana Pasal", "ए किराना पसल", SELLER_PAN)
    assert bill["seller_address"] == "Baneshwor, Kathmandu"
    # Buyer: name taken from the sale; phone normalised.
    assert (bill["customer_name"], bill["customer_pan"], bill["customer_phone"]) == ("Sita", "609876543", "9811111111")
    # Lines and money exactly as the sale: 2 × 150 + 50.50 − 0.50.
    assert [(i["description"], i["unit"], i["quantity"], i["unit_price"], i["line_total"]) for i in bill["items"]] == [
        ("Basmati Rice", "kg", "2.000", "150.00", "300.00"),
        ("Delivery", "service", "1.000", "50.50", "50.50"),
    ]
    assert (bill["subtotal"], bill["discount_amount"], bill["total_amount"]) == ("350.50", "0.50", "350.00")
    assert sale["total_amount"] == "350.00"
    assert bill["amount_in_words_en"] == "Rupees Three Hundred Fifty Only"
    assert bill["amount_in_words_ne"] == "रुपैयाँ तीन सय पचास मात्र"
    assert not any("vat" in key.lower() for key in bill)

    # The sale now points at its bill.
    tx = client.get(f"{shop['url']}/transactions/{sale['id']}", headers=shop["owner"].headers).json()
    assert (tx["bill_id"], tx["bill_number"]) == (bill["id"], bill["bill_number"])

    # Later profile edits don't touch an issued bill.
    renamed = client.patch(shop["url"], json={"address": "New Road, Kathmandu"}, headers=shop["owner"].headers)
    assert renamed.status_code == 200
    again = client.get(f"{shop['url']}/bills/{bill['id']}", headers=shop["owner"].headers).json()
    assert again["seller_address"] == "Baneshwor, Kathmandu"
    client.patch(shop["url"], json={"address": "Baneshwor, Kathmandu"}, headers=shop["owner"].headers)


def test_sale_and_bill_in_one_step_survive_a_retry(client: TestClient, shop: dict[str, Any]) -> None:
    key = str(uuid.uuid4())
    body = {"discount": "10", "party_name": "Hari", "bill": {"customer_pan": "123123123"}}
    first = _sale(client, shop, key=key, **body)
    assert first.status_code == 201, first.text
    second = _sale(client, shop, key=key, **body)
    assert second.status_code == 201, second.text
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["bill_id"] is not None
    assert first.json()["bill_id"] == second.json()["bill_id"]
    assert first.json()["total_amount"] == "340.50"  # 350.50 − 10

    rows = as_user(shop["owner"], "select count(*) as n from public.bills where transaction_id = $1",
                   uuid.UUID(first.json()["id"]))
    assert rows[0]["n"] == 1
    bill = client.get(f"{shop['url']}/bills/{first.json()['bill_id']}", headers=shop["owner"].headers).json()
    assert (bill["customer_name"], bill["customer_pan"], bill["discount_amount"]) == ("Hari", "123123123", "10.00")


def test_bad_bill_details_leave_no_sale_behind(client: TestClient, shop: dict[str, Any]) -> None:
    """Sale and bill are one database transaction: if the bill fails, so does the sale."""
    other = shop["other"]

    def count() -> int:
        return len(client.get(f"{shop['other_url']}/transactions?limit=100", headers=other.headers).json()["items"])

    before = count()
    # Business B has no PAN, so the bill fails — and must take the sale with it.
    response = client.post(
        f"{shop['other_url']}/transactions",
        json={"type": "sale", "items": [{"name": "Tea", "quantity": "1", "unit_price": "25"}], "bill": {}},
        headers=shop["other"].headers | {"Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "pan_required"
    assert count() == before


def test_discount_rules(client: TestClient, shop: dict[str, Any]) -> None:
    too_big = _sale(client, shop, discount="350.51")
    assert too_big.status_code == 422
    assert too_big.json()["detail"]["code"] == "invalid_transaction"
    whole = _new_sale(client, shop, discount="350.50")
    assert whole["total_amount"] == "0.00"
    expense = client.post(
        f"{shop['url']}/transactions",
        json={"type": "expense", "amount": "100", "category": "rent", "discount": "5"},
        headers=shop["owner"].headers | {"Idempotency-Key": str(uuid.uuid4())},
    )
    assert expense.status_code == 422


def test_discount_reaches_sales_and_profit(client: TestClient, shop: dict[str, Any]) -> None:
    def today() -> dict[str, Any]:
        return client.get(f"{shop['url']}/summary?period=day", headers=shop["owner"].headers).json()

    before = today()
    _new_sale(client, shop, discount="20.50")  # 350.50 − 20.50 = 330.00; cost 2 × 120
    after = today()
    assert Decimal(after["sales"]) - Decimal(before["sales"]) == Decimal("330.00")
    assert Decimal(after["cost_of_goods_sold"]) - Decimal(before["cost_of_goods_sold"]) == Decimal("240.00")
    assert Decimal(after["profit"]) - Decimal(before["profit"]) == Decimal("90.00")


# ── one bill per sale; cancel and void ──────────────────────────────


def test_second_bill_refused_cancel_then_rebill(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _new_sale(client, shop)
    first = _bill(client, shop, sale["id"]).json()
    again = _bill(client, shop, sale["id"])
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "already_billed"

    url = f"{shop['url']}/bills/{first['id']}/cancel"
    assert client.post(url, json={"reason": "x"}, headers=shop["staff"].headers).status_code == 403
    assert client.post(url, json={"reason": "  "}, headers=shop["owner"].headers).status_code == 422
    cancelled = client.post(url, json={"reason": "Wrong customer name"}, headers=shop["owner"].headers)
    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert (body["status"], body["cancel_reason"], body["bill_number"]) == ("cancelled", "Wrong customer name",
                                                                             first["bill_number"])
    assert body["cancelled_by_name"]
    assert client.post(url, json={"reason": "again"}, headers=shop["owner"].headers).status_code == 409

    # The sale itself stays, and can be billed again under a NEW number.
    tx = client.get(f"{shop['url']}/transactions/{sale['id']}", headers=shop["owner"].headers).json()
    assert (tx["status"], tx["bill_id"]) == ("posted", None)
    second = _bill(client, shop, sale["id"], customer_name="Gita")
    assert second.status_code == 201, second.text
    assert _sequence(second.json()) > _sequence(first)


def test_voiding_a_sale_cancels_its_bill(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _new_sale(client, shop)
    bill = _bill(client, shop, sale["id"]).json()
    voided = client.post(f"{shop['url']}/transactions/{sale['id']}/void", json={"reason": "Customer returned it"},
                         headers=shop["owner"].headers)
    assert voided.status_code == 200, voided.text
    after = client.get(f"{shop['url']}/bills/{bill['id']}", headers=shop["owner"].headers).json()
    assert after["status"] == "cancelled"
    assert after["cancel_reason"] == "Sale voided: Customer returned it"

    refused = _bill(client, shop, sale["id"])
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "transaction_voided"

    async def audit() -> list[asyncpg.Record]:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            return await connection.fetch(
                "select action from public.audit_log where entity_type = 'bill' and entity_id = $1 order by created_at",
                uuid.UUID(bill["id"]),
            )
        finally:
            await connection.close()

    assert [row["action"] for row in asyncio.run(audit())] == ["create", "cancel"]


def test_only_sales_can_be_billed(client: TestClient, shop: dict[str, Any]) -> None:
    expense = client.post(
        f"{shop['url']}/transactions", json={"type": "expense", "amount": "100", "category": "rent"},
        headers=shop["owner"].headers | {"Idempotency-Key": str(uuid.uuid4())},
    ).json()
    response = _bill(client, shop, expense["id"])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_bill"


# ── numbering ───────────────────────────────────────────────────────


def test_fifty_concurrent_bills_get_consecutive_numbers(shop: dict[str, Any]) -> None:
    """50 bills issued at once, plus 10 attempts that roll back after taking
    a number: the 50 issued bills must hold 50 consecutive numbers."""
    owner = shop["owner"]
    business_id = uuid.UUID(shop["business_id"])
    claims = json.dumps(owner.claims)
    items = json.dumps([{"name": "Tea", "quantity": "1", "unit_price": "25"}])

    async def connect_as_owner(connection: asyncpg.Connection) -> None:
        await connection.execute("select set_config('request.jwt.claims', $1, true)", claims)
        await connection.execute("set local role authenticated")

    async def make_sales(count: int) -> list[uuid.UUID]:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            ids = []
            for _ in range(count):
                async with connection.transaction():
                    await connect_as_owner(connection)
                    ids.append(await connection.fetchval(
                        "select public.record_transaction($1, 'sale', $2::jsonb, null, null, 'cash', null, null,"
                        " null, 'manual', $3, 'h')",
                        business_id, items, uuid.uuid4(),
                    ))
            return ids
        finally:
            await connection.close()

    # The session pooler allows 15 clients; leave room for the app.
    gate = asyncio.Semaphore(10)

    async def issue(transaction_id: uuid.UUID, roll_back: bool) -> str | None:
        async with gate:
            connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
            try:
                transaction = connection.transaction()
                await transaction.start()
                await connect_as_owner(connection)
                bill_id = await connection.fetchval(
                    "select public.create_bill($1, null, null, null, null)", transaction_id
                )
                number = await connection.fetchval("select bill_number from public.bills where id = $1", bill_id)
                await asyncio.sleep(0.05)  # hold the number a moment so others queue behind it
                if roll_back:
                    await transaction.rollback()
                    return None
                await transaction.commit()
                return str(number)
            finally:
                await connection.close()

    async def run() -> list[str | None]:
        sales = await make_sales(60)
        flags = [index % 6 == 5 for index in range(60)]  # every 6th attempt rolls back → 10 of 60
        return await asyncio.gather(*(issue(tx, flag) for tx, flag in zip(sales, flags, strict=True)))

    results = asyncio.run(run())
    issued = [number for number in results if number is not None]
    assert len(issued) == 50
    assert len(set(issued)) == 50, "duplicate bill numbers"
    fiscal_years = {number.rsplit("-", 1)[0] for number in issued}
    assert fiscal_years == {_fiscal_year(_today())}
    sequence = sorted(int(number.rsplit("-", 1)[1]) for number in issued)
    assert sequence == list(range(sequence[0], sequence[0] + 50)), "gap in bill numbers"

    # And the whole fiscal year so far has no gaps either (all tests' bills).
    rows = as_user(owner, "select sequence_no from public.bills where fiscal_year = $1 order by sequence_no",
                   _fiscal_year(_today()))
    all_numbers = [row["sequence_no"] for row in rows]
    assert all_numbers == list(range(1, len(all_numbers) + 1))


# ── integrity and access ────────────────────────────────────────────


def test_bills_cannot_be_edited(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _new_sale(client, shop)
    bill = _bill(client, shop, sale["id"]).json()
    bill_id = uuid.UUID(bill["id"])
    # The app role has no write grants at all.
    for sql in (
        "update public.bills set customer_name = 'X' where id = $1",
        "update public.bill_items set unit_price = 0 where bill_id = $1",
        "delete from public.bills where id = $1",
        "update public.bill_sequences set last_number = 0 where business_id = (select business_id from public.bills where id = $1)",
    ):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            as_user(shop["owner"], sql, bill_id)

    # Even the database owner can't edit an issued bill (trigger).
    async def as_admin(sql: str) -> None:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            await connection.execute(sql, bill_id)
        finally:
            await connection.close()

    for sql in (
        "update public.bills set total_amount = 1, subtotal = 1 where id = $1",
        "update public.bills set status = 'issued', customer_name = 'X' where id = $1",
        "update public.bill_items set description = 'X' where bill_id = $1",
    ):
        with pytest.raises(asyncpg.RaiseError, match="ledger_append_only"):
            asyncio.run(as_admin(sql))


def test_staff_issue_and_view_but_cannot_cancel(client: TestClient, shop: dict[str, Any]) -> None:
    staff = shop["staff"]
    sale = _sale(client, shop, user=staff)
    assert sale.status_code == 201, sale.text
    bill = _bill(client, shop, sale.json()["id"], user=staff)
    assert bill.status_code == 201, bill.text
    listed = client.get(f"{shop['url']}/bills", headers=staff.headers)
    assert listed.status_code == 200
    assert bill.json()["id"] in [b["id"] for b in listed.json()["items"]]
    cancel = client.post(f"{shop['url']}/bills/{bill.json()['id']}/cancel", json={"reason": "x"},
                         headers=staff.headers)
    assert cancel.status_code == 403


def test_other_business_cannot_see_or_bill(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _new_sale(client, shop)
    bill = _bill(client, shop, sale["id"]).json()
    other = shop["other"]
    # Through A's URL: not a member → 404.
    assert client.get(f"{shop['url']}/bills/{bill['id']}", headers=other.headers).status_code == 404
    # Through B's own URL with A's ids → 404, nothing leaks.
    assert client.get(f"{shop['other_url']}/bills/{bill['id']}", headers=other.headers).status_code == 404
    assert client.post(f"{shop['other_url']}/bills", json={"transaction_id": sale["id"]},
                       headers=other.headers).status_code == 404
    assert client.get(f"{shop['other_url']}/bills/{bill['id']}/pdf", headers=other.headers).status_code == 404
    # Directly in Postgres.
    assert as_user(other, "select * from public.bills where id = $1", uuid.UUID(bill["id"])) == []
    assert as_user(other, "select * from public.bill_items where bill_id = $1", uuid.UUID(bill["id"])) == []
    with pytest.raises(asyncpg.InsufficientPrivilegeError):  # the counters aren't readable at all
        as_user(other, "select * from public.bill_sequences")
    with pytest.raises(asyncpg.RaiseError, match="transaction_not_found"):
        as_user(other, "select public.create_bill($1, null, null, null, null)", uuid.UUID(sale["id"]))
    with pytest.raises(asyncpg.RaiseError, match="bill_not_found"):
        as_user(other, "select public.cancel_bill($1, 'x')", uuid.UUID(bill["id"]))


def test_list_filters_and_pages(client: TestClient, shop: dict[str, Any]) -> None:
    owner = shop["owner"]
    fy = _fiscal_year(_today())
    first = client.get(f"{shop['url']}/bills", params={"limit": 3, "fiscal_year": fy}, headers=owner.headers).json()
    assert len(first["items"]) == 3 and first["next_cursor"]
    second = client.get(f"{shop['url']}/bills", params={"limit": 3, "fiscal_year": fy, "cursor": first["next_cursor"]},
                        headers=owner.headers).json()
    seen = [b["id"] for b in first["items"]] + [b["id"] for b in second["items"]]
    assert len(set(seen)) == 6
    issued_at = [b["issued_at"] for b in first["items"] + second["items"]]
    assert issued_at == sorted(issued_at, reverse=True)
    cancelled = client.get(f"{shop['url']}/bills", params={"status": "cancelled"}, headers=owner.headers).json()
    assert cancelled["items"] and all(b["status"] == "cancelled" for b in cancelled["items"])
    previous_year = client.get(f"{shop['url']}/bills", params={"fiscal_year": "2070/71"}, headers=owner.headers)
    assert previous_year.json()["items"] == []
    assert client.get(f"{shop['url']}/bills", params={"fiscal_year": "2083"}, headers=owner.headers).status_code == 422


def test_pdf(client: TestClient, shop: dict[str, Any]) -> None:
    sale = _new_sale(client, shop, discount="0.50", party_name="श्री क्षेत्री")
    bill = _bill(client, shop, sale["id"]).json()
    response = client.get(f"{shop['url']}/bills/{bill['id']}/pdf", params={"lang": "ne", "paper": "a5"},
                          headers=shop["staff"].headers)
    try:
        from weasyprint import HTML  # noqa: F401
    except OSError:
        # This machine has no Pango: the API must say so, not crash.
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "pdf_unavailable"
        return
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert bill["bill_number"].replace("/", "-") in response.headers["content-disposition"]
    english = client.get(f"{shop['url']}/bills/{bill['id']}/pdf", params={"lang": "en"}, headers=shop["owner"].headers)
    assert english.status_code == 200 and english.content.startswith(b"%PDF")
    assert client.get(f"{shop['url']}/bills/{bill['id']}/pdf", params={"lang": "fr"},
                      headers=shop["owner"].headers).status_code == 422


def test_unknown_bill_is_404(client: TestClient, shop: dict[str, Any]) -> None:
    missing = uuid.uuid4()
    assert client.get(f"{shop['url']}/bills/{missing}", headers=shop["owner"].headers).status_code == 404
    response = _bill(client, shop, str(missing))
    assert response.status_code == 404


def test_fiscal_year_table_matches_the_app_calendar() -> None:
    """The database's fiscal years agree with Python's BS calendar."""

    async def fetch() -> list[asyncpg.Record]:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            return await connection.fetch("select * from public.bs_fiscal_years order by starts_on")
        finally:
            await connection.close()

    years = asyncio.run(fetch())
    assert years[0]["starts_on"] == bs_calendar.FIRST_AD
    assert years[-1]["ends_on"] == bs_calendar.LAST_AD
    for previous, current in zip(years, years[1:], strict=False):
        assert current["starts_on"] == previous["ends_on"] + timedelta(days=1)
        assert bs_calendar.to_bs(current["starts_on"]).month == 4
        assert bs_calendar.to_bs(current["starts_on"]).day == 1
        assert current["fiscal_year"] == _fiscal_year(current["starts_on"])
