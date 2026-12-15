"""Phase 8: CSV export of a BS month's transactions, against the real project.

Owner only; the month's rows oldest first, voided ones marked; Excel-safe
(BOM, formula-looking text kept as text); other businesses get 404.
"""

import csv
import io
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core import bs_calendar
from app.services.bookkeeping import nepal_today
from tests.integration.support import SupabaseUser, requires_supabase

pytestmark = requires_supabase


@pytest.fixture(scope="module")
def shop(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> dict[str, Any]:
    owner = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    added = client.post(f"{url}/members", json={"email": users["staff_c"].email}, headers=owner.headers)
    assert added.status_code == 201, added.text
    return {"url": url, "owner": owner, "staff": users["staff_c"], "other": users["owner_b"]}


def _post(client: TestClient, shop: dict[str, Any], **body: Any) -> dict[str, Any]:
    response = client.post(
        f"{shop['url']}/transactions",
        json=body,
        headers={**shop["owner"].headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _export(client: TestClient, shop: dict[str, Any], user: SupabaseUser, lang: str = "en") -> Any:
    today = bs_calendar.to_bs(nepal_today())
    return client.get(
        f"{shop['url']}/transactions/export",
        params={"bs_year": today.year, "bs_month": today.month, "lang": lang},
        headers=user.headers,
    )


def test_owner_downloads_the_month_as_csv(client: TestClient, shop: dict[str, Any]) -> None:
    _post(client, shop, type="expense", amount="400", category="other", note="=1+1 snacks")
    sale = _post(client, shop, type="sale", items=[{"name": "चामल", "unit": "kg", "quantity": "5", "unit_price": "200"}])
    voided = _post(client, shop, type="income", amount="50", category="other")
    response = client.post(
        f"{shop['url']}/transactions/{voided['id']}/void", json={"reason": "typed twice"}, headers=shop["owner"].headers
    )
    assert response.status_code == 200, response.text

    response = _export(client, shop, shop["owner"])
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"] and ".csv" in response.headers["content-disposition"]
    assert response.content.startswith("\ufeff".encode())  # BOM: Excel shows Devanagari
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][:4] == ["Date (BS)", "Date (AD)", "Time", "Type"]
    body = rows[1:]
    assert [row[3] for row in body] == ["Expense", "Sale", "Other income"]  # oldest first
    assert body[0][15] == "'=1+1 snacks"  # stays text in a spreadsheet
    assert body[1][4].startswith("चामल") and body[1][9] == sale["total_amount"]
    assert body[2][10] == "Voided" and body[2][11] == "typed twice"

    nepali = _export(client, shop, shop["owner"], lang="ne")
    header = next(csv.reader(io.StringIO(nepali.content.decode("utf-8-sig"))))
    assert header[0] == "मिति (वि.सं.)"


def test_only_the_owner_can_export(client: TestClient, shop: dict[str, Any]) -> None:
    staff = _export(client, shop, shop["staff"])
    assert staff.status_code == 403
    assert _export(client, shop, shop["other"]).status_code == 404
    bad = client.get(
        f"{shop['url']}/transactions/export", params={"bs_year": 1900, "bs_month": 1}, headers=shop["owner"].headers
    )
    assert bad.status_code == 422
