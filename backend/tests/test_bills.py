"""Phase 5 unit tests: amounts in words, money formatting, the bill page,
fiscal years, request validation and error mapping. No database needed."""

import importlib.util
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.bills import pdf
from app.core import bs_calendar
from app.core.amount_words import _NE, amount_in_words_en, amount_in_words_ne
from app.core.errors import http_error_from_db
from app.schemas.bills import BillCreate, BillDetailOut, BillItemOut
from app.schemas.bookkeeping import TransactionCreate

# ── amount in words ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("amount", "english", "nepali"),
    [
        ("0", "Rupees Zero Only", "रुपैयाँ शून्य मात्र"),
        ("0.50", "Rupees Zero and Fifty Paisa Only", "रुपैयाँ शून्य र पचास पैसा मात्र"),
        ("1", "Rupees One Only", "रुपैयाँ एक मात्र"),
        ("21", "Rupees Twenty-One Only", "रुपैयाँ एक्काइस मात्र"),
        ("105", "Rupees One Hundred Five Only", "रुपैयाँ एक सय पाँच मात्र"),
        ("350", "Rupees Three Hundred Fifty Only", "रुपैयाँ तीन सय पचास मात्र"),
        ("12345", "Rupees Twelve Thousand Three Hundred Forty-Five Only", "रुपैयाँ बाह्र हजार तीन सय पैँतालीस मात्र"),
        ("100000", "Rupees One Lakh Only", "रुपैयाँ एक लाख मात्र"),
        (
            "123456.50",
            "Rupees One Lakh Twenty-Three Thousand Four Hundred Fifty-Six and Fifty Paisa Only",
            "रुपैयाँ एक लाख तेइस हजार चार सय छपन्न र पचास पैसा मात्र",
        ),
        ("10000000", "Rupees One Crore Only", "रुपैयाँ एक करोड मात्र"),
        ("2500000000", "Rupees Two Hundred Fifty Crore Only", "रुपैयाँ दुई सय पचास करोड मात्र"),
    ],
)
def test_amount_in_words(amount: str, english: str, nepali: str) -> None:
    assert amount_in_words_en(Decimal(amount)) == english
    assert amount_in_words_ne(Decimal(amount)) == nepali


def test_amount_in_words_rounds_half_up_to_the_paisa() -> None:
    assert amount_in_words_en(Decimal("0.005")) == "Rupees Zero and One Paisa Only"
    assert amount_in_words_en(Decimal("1.994")) == "Rupees One and Ninety-Nine Paisa Only"
    assert amount_in_words_en(Decimal("1.995")) == "Rupees Two Only"


def test_amount_in_words_covers_the_largest_stored_amount() -> None:
    words = amount_in_words_en(Decimal("999999999999.99"))
    assert words.startswith("Rupees Ninety-Nine Thousand Nine Hundred Ninety-Nine Crore")
    assert words.endswith("and Ninety-Nine Paisa Only")


def test_nepali_number_words_are_all_distinct() -> None:
    assert len(set(_NE)) == 100
    assert _NE[10] == "दश" and _NE[50] == "पचास" and _NE[99] == "उनान्सय"


def test_negative_amounts_are_refused() -> None:
    with pytest.raises(ValueError):
        amount_in_words_en(Decimal("-1"))


# ── formatting ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("value", "text"),
    [("0", "0.00"), ("5.5", "5.50"), ("999", "999.00"), ("1000", "1,000.00"), ("123456.5", "1,23,456.50"),
     ("12345678.9", "1,23,45,678.90"), ("-1500", "-1,500.00")],
)
def test_format_npr_groups_the_south_asian_way(value: str, text: str) -> None:
    assert pdf.format_npr(Decimal(value)) == text


# ── the bill page ───────────────────────────────────────────────────


def _bill(**changes: object) -> BillDetailOut:
    items = [BillItemOut(line_no=1, product_id=None, description="<b>Rice</b> & dal", unit="kg",
                         quantity=Decimal("2.500"), unit_price=Decimal("100.00"), line_total=Decimal("250.00"))]
    fields: dict[str, object] = dict(
        id=uuid.uuid4(), transaction_id=uuid.uuid4(), bill_number="2083/84-000007", fiscal_year="2083/84",
        bill_date=date(2026, 12, 13), bill_date_bs="2083-08-27", issued_at=datetime.now(UTC), issued_by_name="Ram",
        customer_name="Sita <script>", total_amount=Decimal("250.00"), status="issued", cancelled_at=None,
        cancel_reason=None, seller_name="Ram Store", seller_name_ne="राम स्टोर", seller_pan="123456789",
        seller_address=None, seller_phone=None, customer_pan=None, customer_address=None, customer_phone=None,
        payment_method="cash", subtotal=Decimal("250.00"), discount_amount=Decimal("0.00"), cancelled_by_name=None,
        created_via="manual", amount_in_words_en="", amount_in_words_ne="", items=items,
    )
    fields.update(changes)
    return BillDetailOut.model_validate(fields)


def test_bill_page_nepali() -> None:
    html = pdf.render_html(_bill(), "ne", "a4", "Ram")
    assert "राम स्टोर" in html and "2083/84-000007" in html
    assert "27 मंसिर 2083" in html and "13 Dec 2026" in html
    assert "2.5 केजी" in html and "रु 250.00" in html
    assert "रुपैयाँ दुई सय पचास मात्र" in html
    assert "size: A4" in html


def test_bill_page_english_a5() -> None:
    html = pdf.render_html(_bill(), "en", "a5", "Ram")
    assert ">Ram Store<" in html and "27 Mangsir 2083" in html and "2.5 kg" in html
    assert "Rupees Two Hundred Fifty Only" in html
    assert "size: A5" in html


def test_bill_page_escapes_what_people_typed() -> None:
    html = pdf.render_html(_bill(), "en", "a4", "Ram")
    assert "<script>" not in html and "Sita &lt;script&gt;" in html
    assert "&lt;b&gt;Rice&lt;/b&gt; &amp; dal" in html


def test_discount_row_only_when_there_is_one() -> None:
    assert "Discount" not in pdf.render_html(_bill(), "en", "a4", None)
    discounted = _bill(subtotal=Decimal("250.00"), discount_amount=Decimal("10.00"), total_amount=Decimal("240.00"))
    html = pdf.render_html(discounted, "en", "a4", None)
    assert "Discount" in html and "− 10.00" in html and "Rupees Two Hundred Forty Only" in html


def test_cancelled_bill_says_so() -> None:
    html = pdf.render_html(_bill(status="cancelled", cancel_reason="Wrong name"), "ne", "a4", None)
    assert "यो बिल रद्द गरिएको छ: Wrong name" in html and "class=\"stamp\"" in html


def test_no_vat_anywhere_in_a_bill() -> None:
    """Brief §4: PAN bills only — no VAT field or calculation."""
    for language in ("ne", "en"):
        html = pdf.render_html(_bill(), language, "a4", None).lower()  # type: ignore[arg-type]
        assert "vat" not in html and "भ्याट" not in html and "tax" not in html
    assert not any("vat" in name for name in BillDetailOut.model_fields)
    template = (Path(pdf.__file__).parent / "templates" / "bill.html").read_text(encoding="utf-8").lower()
    assert "vat" not in template


def test_fonts_are_bundled() -> None:
    fonts = Path(pdf.__file__).parent / "fonts"
    for name in ("Hind-Regular.ttf", "Hind-SemiBold.ttf", "NotoSansDevanagari-Digits.ttf",
                 "OFL-Hind.txt", "OFL-NotoSansDevanagari.txt"):
        assert (fonts / name).is_file(), name


# ── fiscal years (migration 0005) ───────────────────────────────────


def _migration() -> object:
    path = Path(__file__).parents[1] / "migrations" / "versions" / "0005_bills.py"
    spec = importlib.util.spec_from_file_location("_migration_0005", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fiscal_years_start_on_shrawan_1_and_cover_the_calendar() -> None:
    import re

    sql = _migration().UPGRADE_SQL  # type: ignore[attr-defined]
    rows = [(fy, date.fromisoformat(start), date.fromisoformat(end))
            for fy, start, end in re.findall(r"\('(\d{4}/\d{2})', date '([\d-]+)', date '([\d-]+)'\)", sql)]
    assert rows[0][1] == bs_calendar.FIRST_AD and rows[-1][2] == bs_calendar.LAST_AD
    for (_, _, previous_end), (label, start, _) in zip(rows, rows[1:], strict=False):
        assert start == previous_end + timedelta(days=1)
        bs = bs_calendar.to_bs(start)
        assert (bs.month, bs.day) == (4, 1)
        assert label == f"{bs.year}/{(bs.year + 1) % 100:02d}"
    assert ("2083/84", date(2026, 7, 17), date(2027, 7, 16)) in rows


def test_migration_patches_apply_exactly_once() -> None:
    module = _migration()
    assert "p_discount numeric default 0" in module.NEW_RECORD  # type: ignore[attr-defined]
    assert "Sale voided: " in module.NEW_VOID  # type: ignore[attr-defined]
    assert "new.discount_amount" in module.NEW_GUARD  # type: ignore[attr-defined]


# ── requests ────────────────────────────────────────────────────────


def _sale(**extra: object) -> dict[str, object]:
    return {"type": "sale", "items": [{"name": "Tea", "quantity": "1", "unit_price": "25"}]} | extra


def test_discount_and_bill_only_on_sales() -> None:
    TransactionCreate.model_validate(_sale(discount="5", bill={"customer_pan": "123456789"}))
    for body in (
        {"type": "expense", "amount": "10", "discount": "1"},
        {"type": "expense", "amount": "10", "bill": {}},
        {"type": "purchase", "items": [{"name": "Rice", "quantity": "1", "unit_price": "5"}], "discount": "1"},
    ):
        with pytest.raises(ValidationError):
            TransactionCreate.model_validate(body)
    with pytest.raises(ValidationError):
        TransactionCreate.model_validate(_sale(discount="-1"))
    with pytest.raises(ValidationError):
        TransactionCreate.model_validate(_sale(discount="1.005"))


def test_bill_customer_validation() -> None:
    created = BillCreate.model_validate({"transaction_id": str(uuid.uuid4()), "customer_phone": "98-1111 1111",
                                         "customer_name": "  Sita  "})
    assert created.customer_phone == "9811111111" and created.customer_name == "Sita"
    for bad in ({"customer_pan": "12345678"}, {"customer_pan": "12345678a"}, {"customer_phone": "12"},
                {"customer_name": "x" * 121}, {"unknown": 1}):
        with pytest.raises(ValidationError):
            BillCreate.model_validate({"transaction_id": str(uuid.uuid4())} | bad)


# ── errors ──────────────────────────────────────────────────────────


class _Fake(Exception):
    def __init__(self, message: str) -> None:
        self.orig = message


@pytest.mark.parametrize(
    ("message", "status", "code"),
    [("bill_not_found", 404, "bill_not_found"), ("already_billed", 409, "already_billed"),
     ("already_cancelled", 409, "already_cancelled"), ("transaction_voided", 409, "transaction_voided"),
     ("pan_required", 422, "pan_required"), ("invalid_bill", 422, "invalid_bill"),
     ("calendar_out_of_range", 422, "calendar_out_of_range")],
)
def test_bill_errors_map(message: str, status: int, code: str) -> None:
    error = http_error_from_db(_Fake(f'ERROR: {message}\nCONTEXT: PL/pgSQL function'))  # type: ignore[arg-type]
    assert error is not None
    assert (error.status_code, error.detail["code"]) == (status, code)  # type: ignore[index]
