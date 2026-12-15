"""Bill PDF rendering (WeasyPrint: HTML/CSS → PDF, docs/00-architecture.md).

WeasyPrint shapes text with HarfBuzz via Pango, so Devanagari conjuncts and
vowel signs (श्री, क्ष, द्ध) come out right. The Hind font is bundled in
app/bills/fonts so the output doesn't depend on fonts installed on the server.
Hind draws Nepali digits (०–९) with Latin shapes, so those ten characters
come from a 4 KB subset of Noto Sans Devanagari — a customer's "वडा नं. ४"
prints as typed.

PDFs are rendered on request rather than stored: a bill never changes after
it is issued (only its status can become cancelled, which the PDF shows), so
the same bill always gives the same document (D20).
"""

import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core import bs_calendar
from app.core.amount_words import amount_in_words
from app.core.config import get_settings
from app.schemas.bills import BillDetailOut, BillLanguage, PaperSize

_HERE = Path(__file__).parent
_FONTS = _HERE / "fonts"
_env = Environment(loader=FileSystemLoader(_HERE / "templates"), autoescape=select_autoescape(["html"]))

TEXT: dict[str, dict[str, str]] = {
    "ne": {
        "title": "बिल",
        "pan": "प्यान नं.",
        "phone": "फोन",
        "customer": "ग्राहक",
        "customer_pan": "ग्राहकको प्यान",
        "address": "ठेगाना",
        "bill_no": "बिल नं.",
        "date": "मिति",
        "payment": "भुक्तानी",
        "sn": "क्र.सं.",
        "description": "विवरण",
        "quantity": "परिमाण",
        "rate": "दर",
        "amount": "रकम",
        "subtotal": "जम्मा",
        "discount": "छुट",
        "total": "कुल रकम",
        "in_words": "अक्षरमा",
        "issued_by": "बिल बनाउने",
        "signature": "अधिकृत हस्ताक्षर",
        "cancelled": "यो बिल रद्द गरिएको छ",
        "cancelled_stamp": "रद्द",
        "footer": "बाँकीकोसँग बाट बनाइएको",
    },
    "en": {
        "title": "INVOICE",
        "pan": "PAN",
        "phone": "Phone",
        "customer": "Customer",
        "customer_pan": "Customer PAN",
        "address": "Address",
        "bill_no": "Bill no.",
        "date": "Date",
        "payment": "Payment",
        "sn": "S.N.",
        "description": "Description",
        "quantity": "Qty",
        "rate": "Rate",
        "amount": "Amount",
        "subtotal": "Subtotal",
        "discount": "Discount",
        "total": "Total",
        "in_words": "In words",
        "issued_by": "Issued by",
        "signature": "Authorised signature",
        "cancelled": "This bill has been cancelled",
        "cancelled_stamp": "CANCELLED",
        "footer": "Made with Baaki Ko Sanga",
    },
}

UNITS = {
    "pcs": ("वटा", "pcs"),
    "kg": ("केजी", "kg"),
    "g": ("ग्राम", "g"),
    "ltr": ("लिटर", "ltr"),
    "ml": ("एमएल", "ml"),
    "packet": ("प्याकेट", "packet"),
    "box": ("बट्टा", "box"),
    "plate": ("प्लेट", "plate"),
    "service": ("सेवा", "service"),
}
PAYMENTS = {
    "cash": ("नगद", "Cash"),
    "qr_wallet": ("QR / वालेट", "QR / wallet"),
    "bank": ("बैंक", "Bank"),
    "other": ("अन्य", "Other"),
    "credit": ("उधारो", "Credit"),
}


class PdfUnavailable(RuntimeError):
    """WeasyPrint's system libraries (Pango) aren't installed on this machine."""


def format_npr(value: Decimal) -> str:
    """1,23,456.50 — South Asian digit grouping, always two decimals."""
    sign = "-" if value < 0 else ""
    whole, fraction = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join([*groups, tail])
    return f"{sign}{whole}.{fraction}"


def format_quantity(value: Decimal) -> str:
    return format(value.normalize(), "f")


def render_html(bill: BillDetailOut, language: BillLanguage, paper: PaperSize, issued_by: str | None) -> str:
    pick = 0 if language == "ne" else 1
    bs = bs_calendar.to_bs(bill.bill_date)
    months = bs_calendar.MONTHS_NE if language == "ne" else bs_calendar.MONTHS_EN
    context: dict[str, Any] = {
        "lang": language,
        "t": TEXT[language],
        "bill": bill,
        "paper": paper,
        "page_size": "A4" if paper == "a4" else "A5",
        "font_regular": (_FONTS / "Hind-Regular.ttf").as_uri(),
        "font_semibold": (_FONTS / "Hind-SemiBold.ttf").as_uri(),
        "font_digits": (_FONTS / "NotoSansDevanagari-Digits.ttf").as_uri(),
        "seller_name": (bill.seller_name_ne or bill.seller_name) if language == "ne" else bill.seller_name,
        "date_bs": f"{bs.day} {months[bs.month - 1]} {bs.year}",
        "date_ad": bill.bill_date.strftime("%d %b %Y"),
        "payment": PAYMENTS[bill.payment_method][pick],
        "items": [
            {
                "line_no": item.line_no,
                "description": item.description,
                "quantity": format_quantity(item.quantity),
                "unit": UNITS[item.unit][pick],
                "unit_price": format_npr(item.unit_price),
                "line_total": format_npr(item.line_total),
            }
            for item in bill.items
        ],
        "subtotal": format_npr(bill.subtotal),
        "discount": format_npr(bill.discount_amount),
        "has_discount": bill.discount_amount > 0,
        "total": format_npr(bill.total_amount),
        "words": amount_in_words(bill.total_amount, language),
        "issued_by": issued_by or "—",
    }
    return _env.get_template("bill.html").render(context)


def render_pdf(bill: BillDetailOut, language: BillLanguage, paper: PaperSize, issued_by: str | None) -> bytes:
    # WeasyPrint reads this from the process environment when first imported;
    # let backend/.env supply it too (Windows only).
    dll_directories = get_settings().weasyprint_dll_directories
    if dll_directories and not os.environ.get("WEASYPRINT_DLL_DIRECTORIES"):
        os.environ["WEASYPRINT_DLL_DIRECTORIES"] = dll_directories
    try:
        from weasyprint import HTML  # noqa: PLC0415 — needs system libraries; load only when used
    except OSError as exc:  # Pango / GObject DLLs missing
        raise PdfUnavailable(str(exc)) from exc
    html = render_html(bill, language, paper, issued_by)
    pdf = HTML(string=html, base_url=str(_HERE)).write_pdf()
    assert pdf is not None
    return pdf
