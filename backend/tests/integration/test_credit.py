"""Customer credit (migration 0009) against a REAL Supabase project.

  * Balance = credit given − payments received, over posted entries only.
  * A payment can't exceed what the customer owes.
  * A credit sale books its credit in the same step, at the sale's total;
    voiding the sale voids that credit; the credit can't be voided alone.
  * Retries with the same Idempotency-Key don't double-count.
  * Staff keep the book but can't void; other businesses see nothing;
    the tables can't be written or edited directly.

Setup: tests/integration/support.py.
"""

import uuid
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from tests.integration.support import SupabaseUser, as_user, requires_supabase

pytestmark = requires_supabase


@pytest.fixture(scope="module")
def shop(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> dict[str, Any]:
    a = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    added = client.post(f"{url}/members", json={"email": users["staff_c"].email}, headers=a.headers)
    assert added.status_code == 201, added.text
    product = client.post(
        f"{url}/products",
        json={"name": "Sugar", "unit": "kg", "selling_price": "110", "purchase_price": "95", "opening_stock": "50"},
        headers=a.headers,
    )
    assert product.status_code == 201, product.text
    return {
        "url": url,
        "owner": a,
        "staff": users["staff_c"],
        "other": users["owner_b"],
        "other_url": f"/businesses/{businesses['owner_b']}",
        "sugar": product.json()["id"],
    }


def _customer(client: TestClient, shop: dict[str, Any], name: str, **extra: Any) -> dict[str, Any]:
    response = client.post(f"{shop['url']}/customers", json={"name": name} | extra, headers=shop["owner"].headers)
    assert response.status_code == 201, response.text
    return response.json()


def _entry(client: TestClient, shop: dict[str, Any], customer_id: str, body: dict[str, Any],
           user: SupabaseUser | None = None, key: str | None = None) -> Any:
    headers = (user or shop["owner"]).headers | {"Idempotency-Key": key or str(uuid.uuid4())}
    return client.post(f"{shop['url']}/customers/{customer_id}/entries", json=body, headers=headers)


def test_balance_follows_entries(client: TestClient, shop: dict[str, Any]) -> None:
    hari = _customer(client, shop, "Hari Dai", phone="9841000001")
    assert Decimal(hari["balance"]) == 0 and hari["entries"] == []

    given = _entry(client, shop, hari["id"], {"kind": "given", "amount": "1500", "note": "चामल"})
    assert given.status_code == 201, given.text
    paid = _entry(client, shop, hari["id"], {"kind": "received", "amount": "600.50", "payment_method": "qr_wallet"})
    assert paid.status_code == 201, paid.text
    body = paid.json()
    assert Decimal(body["balance"]) == Decimal("899.50")
    assert Decimal(body["total_given"]) == 1500 and Decimal(body["total_received"]) == Decimal("600.50")
    newest = body["entries"][0]
    assert newest["kind"] == "received" and newest["payment_method"] == "qr_wallet"
    assert Decimal(newest["running_balance"]) == Decimal("899.50")
    assert Decimal(body["entries"][1]["running_balance"]) == 1500

    listed = client.get(f"{shop['url']}/customers", headers=shop["owner"].headers).json()
    assert any(c["id"] == hari["id"] and Decimal(c["balance"]) == Decimal("899.50") for c in listed["items"])
    assert Decimal(listed["total_receivable"]) >= Decimal("899.50")


def test_payment_cannot_exceed_balance(client: TestClient, shop: dict[str, Any]) -> None:
    sita = _customer(client, shop, "Sita Didi")
    assert _entry(client, shop, sita["id"], {"kind": "given", "amount": "500"}).status_code == 201
    too_much = _entry(client, shop, sita["id"], {"kind": "received", "amount": "5000"})
    assert too_much.status_code == 422 and too_much.json()["detail"]["code"] == "exceeds_balance"
    exact = _entry(client, shop, sita["id"], {"kind": "received", "amount": "500"})
    assert exact.status_code == 201 and Decimal(exact.json()["balance"]) == 0


def test_idempotent_retry(client: TestClient, shop: dict[str, Any]) -> None:
    ram = _customer(client, shop, "Ram Bahadur")
    key = str(uuid.uuid4())
    first = _entry(client, shop, ram["id"], {"kind": "given", "amount": "250"}, key=key)
    again = _entry(client, shop, ram["id"], {"kind": "given", "amount": "250"}, key=key)
    assert first.status_code == again.status_code == 201
    assert Decimal(again.json()["balance"]) == 250 and len(again.json()["entries"]) == 1
    different = _entry(client, shop, ram["id"], {"kind": "given", "amount": "999"}, key=key)
    assert different.status_code == 422 and different.json()["detail"]["code"] == "idempotency_conflict"


def test_duplicate_name_and_validation(client: TestClient, shop: dict[str, Any]) -> None:
    _customer(client, shop, "Gopal")
    dup = client.post(f"{shop['url']}/customers", json={"name": " gopal "}, headers=shop["owner"].headers)
    assert dup.status_code == 409 and dup.json()["detail"]["code"] == "duplicate_name"
    bad_phone = client.post(f"{shop['url']}/customers", json={"name": "X", "phone": "12345"}, headers=shop["owner"].headers)
    assert bad_phone.status_code == 422
    gopal = client.get(f"{shop['url']}/customers?q=gop", headers=shop["owner"].headers).json()["items"]
    assert [c["name"] for c in gopal] == ["Gopal"]
    edited = client.patch(f"{shop['url']}/customers/{gopal[0]['id']}", json={"name": "Gopal Shrestha", "phone": "9800000001"},
                          headers=shop["owner"].headers)
    assert edited.status_code == 200 and edited.json()["phone"] == "9800000001"
    payment_on_given = _entry(client, shop, gopal[0]["id"], {"kind": "given", "amount": "1", "payment_method": "cash"})
    assert payment_on_given.status_code == 422


def test_credit_sale_and_void(client: TestClient, shop: dict[str, Any]) -> None:
    kamal = _customer(client, shop, "Kamal")
    sale = client.post(
        f"{shop['url']}/transactions",
        json={"type": "sale", "payment_method": "credit", "customer_id": kamal["id"], "party_name": "Kamal",
              "items": [{"product_id": shop["sugar"], "quantity": "2"}], "discount": "20"},
        headers=shop["staff"].headers | {"Idempotency-Key": str(uuid.uuid4())},
    )
    assert sale.status_code == 201, sale.text
    tx = sale.json()
    assert tx["payment_method"] == "credit" and tx["credit_customer_id"] == kamal["id"]
    assert tx["credit_customer_name"] == "Kamal"

    detail = client.get(f"{shop['url']}/customers/{kamal['id']}", headers=shop["owner"].headers).json()
    assert Decimal(detail["balance"]) == Decimal("200.00")  # 2 × 110 − 20, from the database
    entry = detail["entries"][0]
    assert entry["transaction_id"] == tx["id"] and "Sugar" in entry["transaction_description"]

    alone = client.post(f"{shop['url']}/credit-entries/{entry['id']}/void", json={"reason": "x"},
                        headers=shop["owner"].headers)
    assert alone.status_code == 409 and alone.json()["detail"]["code"] == "void_the_sale"

    voided = client.post(f"{shop['url']}/transactions/{tx['id']}/void", json={"reason": "wrong customer"},
                         headers=shop["owner"].headers)
    assert voided.status_code == 200, voided.text
    after = client.get(f"{shop['url']}/customers/{kamal['id']}", headers=shop["owner"].headers).json()
    assert Decimal(after["balance"]) == 0 and after["entries"][0]["status"] == "voided"


def test_credit_sale_needs_customer(client: TestClient, shop: dict[str, Any]) -> None:
    headers = shop["owner"].headers | {"Idempotency-Key": str(uuid.uuid4())}
    items = [{"product_id": shop["sugar"], "quantity": "1"}]
    no_customer = client.post(f"{shop['url']}/transactions", json={"type": "sale", "payment_method": "credit", "items": items},
                              headers=headers)
    assert no_customer.status_code == 422
    expense = client.post(
        f"{shop['url']}/transactions",
        json={"type": "expense", "amount": "10", "payment_method": "credit", "customer_id": str(uuid.uuid4())},
        headers=shop["owner"].headers | {"Idempotency-Key": str(uuid.uuid4())},
    )
    assert expense.status_code == 422
    ghost = client.post(
        f"{shop['url']}/transactions",
        json={"type": "sale", "payment_method": "credit", "customer_id": str(uuid.uuid4()), "items": items},
        headers=shop["owner"].headers | {"Idempotency-Key": str(uuid.uuid4())},
    )
    assert ghost.status_code == 404 and ghost.json()["detail"]["code"] == "customer_not_found"
    # The failed credit sale left no sale and moved no stock behind.
    stock = client.get(f"{shop['url']}/products/{shop['sugar']}", headers=shop["owner"].headers).json()
    assert Decimal(stock["quantity_on_hand"]) == 50  # opening 50; the voided credit sale gave its 2 back


def test_roles_and_tenancy(client: TestClient, shop: dict[str, Any]) -> None:
    mina = _customer(client, shop, "Mina")
    by_staff = _entry(client, shop, mina["id"], {"kind": "given", "amount": "300"}, user=shop["staff"])
    assert by_staff.status_code == 201
    entry_id = by_staff.json()["entries"][0]["id"]
    staff_void = client.post(f"{shop['url']}/credit-entries/{entry_id}/void", json={"reason": "x"},
                             headers=shop["staff"].headers)
    assert staff_void.status_code == 403
    owner_void = client.post(f"{shop['url']}/credit-entries/{entry_id}/void", json={"reason": "typo"},
                             headers=shop["owner"].headers)
    assert owner_void.status_code == 200 and Decimal(owner_void.json()["balance"]) == 0

    other = shop["other"]
    assert client.get(f"{shop['url']}/customers", headers=other.headers).status_code == 404
    assert client.get(f"{shop['other_url']}/customers/{mina['id']}", headers=other.headers).status_code == 404
    sneaky = client.post(f"{shop['other_url']}/customers/{mina['id']}/entries", json={"kind": "given", "amount": "1"},
                         headers=other.headers | {"Idempotency-Key": str(uuid.uuid4())})
    assert sneaky.status_code == 404
    assert as_user(other, "select * from public.customers where id = $1", uuid.UUID(mina["id"])) == []

    with pytest.raises(asyncpg.PostgresError):
        as_user(shop["owner"], "update public.credit_entries set amount = 1 where id = $1", uuid.UUID(entry_id))
    with pytest.raises(asyncpg.PostgresError):
        as_user(shop["owner"], "insert into public.customers (business_id, name, created_by) "
                "select business_id, 'Direct', created_by from public.customers where id = $1", uuid.UUID(mina["id"]))


def test_dashboard_shows_receivable(client: TestClient, shop: dict[str, Any]) -> None:
    dash = client.get(f"{shop['url']}/dashboard", headers=shop["staff"].headers)
    assert dash.status_code == 200, dash.text
    credit = dash.json()["credit"]
    listed = client.get(f"{shop['url']}/customers", headers=shop["owner"].headers).json()
    assert credit["total_receivable"] == listed["total_receivable"]
    assert credit["customers_owing"] == listed["customers_owing"] >= 1
    assert credit["top"][0]["name"] == "Hari Dai"


def test_dashboard_profit_and_cash(client: TestClient, shop: dict[str, Any]) -> None:
    """Today's profit and cash move by exactly what is recorded; staff see none of it."""
    owner = shop["owner"].headers

    def board() -> dict[str, Any]:
        response = client.get(f"{shop['url']}/dashboard", headers=owner)
        assert response.status_code == 200, response.text
        return response.json()["money"]["today_profit_cash"]

    def tx(body: dict[str, Any]) -> None:
        response = client.post(f"{shop['url']}/transactions", json=body,
                               headers=owner | {"Idempotency-Key": str(uuid.uuid4())})
        assert response.status_code == 201, response.text

    before = board()
    sugar = [{"product_id": shop["sugar"], "quantity": "2"}]  # 2 × 110, cost 2 × 95
    tx({"type": "sale", "payment_method": "cash", "items": sugar})
    bina = _customer(client, shop, "Bina")
    tx({"type": "sale", "payment_method": "credit", "customer_id": bina["id"], "items": sugar})
    assert _entry(client, shop, bina["id"], {"kind": "received", "amount": "100", "payment_method": "cash"}).status_code == 201
    tx({"type": "purchase", "payment_method": "cash", "items": [{"product_id": shop["sugar"], "quantity": "10",
                                                                  "unit_price": "95"}]})
    tx({"type": "expense", "category": "transport", "amount": "30"})
    tx({"type": "income", "category": "commission", "amount": "15"})
    after = board()

    delta = {k: Decimal(after[k]) - Decimal(before[k]) for k in after if k != "unpriced_items"}
    assert delta["cost_of_goods_sold"] == 380  # 4 × 95
    assert delta["gross_profit"] == 60  # 440 − 380
    assert delta["operating_profit"] == 45  # 60 + 15 − 30
    assert delta["purchases"] == 950
    assert delta["cash_sales"] == 220 and delta["credit_sales"] == 220 and delta["credit_received"] == 100
    assert delta["cash_in"] == 335  # 220 + 15 + 100
    assert delta["cash_out"] == 980  # 950 + 30
    assert delta["net_cash"] == -645
    assert after["unpriced_items"] == before["unpriced_items"]
    assert Decimal(after["net_cash"]) == Decimal(after["cash_in"]) - Decimal(after["cash_out"])

    staff = client.get(f"{shop['url']}/dashboard", headers=shop["staff"].headers).json()["money"]
    assert all(value is None for value in staff["today_profit_cash"].values())
    assert staff["today"]["purchases"] is None and staff["today"]["cost_of_goods_sold"] is None


def test_purchase_paid_in_part_and_paid_later(client: TestClient, shop: dict[str, Any]) -> None:
    """A purchase can be paid in part; the rest is owed until paid, and cash only counts what was paid."""
    owner = shop["owner"].headers

    def key() -> dict[str, str]:
        return owner | {"Idempotency-Key": str(uuid.uuid4())}

    def board() -> dict[str, Any]:
        return client.get(f"{shop['url']}/dashboard", headers=owner).json()["money"]["today_profit_cash"]

    before = board()
    stock_before = Decimal(client.get(f"{shop['url']}/products/{shop['sugar']}", headers=owner).json()["quantity_on_hand"])
    body = {"type": "purchase", "payment_method": "cash", "party_name": "Sharma Traders", "amount_paid": "400",
            "items": [{"product_id": shop["sugar"], "quantity": "10", "unit_price": "100"}]}
    headers = key()
    created = client.post(f"{shop['url']}/transactions", json=body, headers=headers)
    assert created.status_code == 201, created.text
    purchase = created.json()
    assert purchase["purchase_unpaid"] == "600.00" and purchase["purchase_still_owed"] == "600.00"
    # Retrying the same request doesn't record it twice.
    again = client.post(f"{shop['url']}/transactions", json=body, headers=headers)
    assert again.status_code == 201 and again.json()["id"] == purchase["id"]
    stock_after = Decimal(client.get(f"{shop['url']}/products/{shop['sugar']}", headers=owner).json()["quantity_on_hand"])
    assert stock_after - stock_before == 10

    mid = board()
    assert Decimal(mid["purchases"]) - Decimal(before["purchases"]) == 1000
    assert Decimal(mid["purchases_unpaid"]) - Decimal(before["purchases_unpaid"]) == 600
    assert Decimal(mid["cash_out"]) - Decimal(before["cash_out"]) == 400
    assert Decimal(mid["payables"]) - Decimal(before["payables"]) == 600

    payables = client.get(f"{shop['url']}/payables", headers=owner).json()
    row = next(p for p in payables["items"] if p["transaction_id"] == purchase["id"])
    assert row["still_owed"] == "600.00" and row["party_name"] == "Sharma Traders"

    pay_url = f"{shop['url']}/transactions/{purchase['id']}/payments"
    too_much = client.post(pay_url, json={"amount": "700"}, headers=key())
    assert too_much.status_code == 422 and too_much.json()["detail"]["code"] == "exceeds_due"
    staff = client.post(pay_url, json={"amount": "100"}, headers=shop["staff"].headers | {"Idempotency-Key": str(uuid.uuid4())})
    assert staff.status_code in (403, 404)
    paid = client.post(pay_url, json={"amount": "250", "payment_method": "bank"}, headers=key())
    assert paid.status_code == 200, paid.text
    assert paid.json()["purchase_paid_later"] == "250.00" and paid.json()["purchase_still_owed"] == "350.00"

    after = board()
    assert Decimal(after["purchase_payments"]) - Decimal(before["purchase_payments"]) == 250
    assert Decimal(after["cash_out"]) - Decimal(before["cash_out"]) == 650  # 400 now + 250 later
    assert Decimal(after["payables"]) - Decimal(before["payables"]) == 350

    rest = client.post(pay_url, json={"amount": "350"}, headers=key())
    assert rest.status_code == 200 and rest.json()["purchase_still_owed"] == "0.00"
    assert all(p["transaction_id"] != purchase["id"] for p in client.get(f"{shop['url']}/payables", headers=owner).json()["items"])
    done = client.post(pay_url, json={"amount": "1"}, headers=key())
    assert done.status_code == 409 and done.json()["detail"]["code"] == "nothing_due"

    over = dict(body, amount_paid="5000")
    bad = client.post(f"{shop['url']}/transactions", json=over, headers=key())
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "paid_exceeds_total"
    assert client.post(f"{shop['url']}/transactions", json={"type": "expense", "amount": "5", "amount_paid": "5"},
                       headers=key()).status_code == 422
