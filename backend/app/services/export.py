"""CSV export of a BS month's transactions, for the owner's accountant (Phase 8).

One row per transaction, voided ones included and marked (an accountant needs
to see them). Opens cleanly in Excel: UTF-8 with a BOM so Devanagari shows,
and cells that start like a formula are prefixed so they stay text.
"""

import csv
import io
import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import bs_calendar
from app.core.security import AuthenticatedUser
from app.schemas.bookkeeping import TransactionOut
from app.services import bookkeeping
from app.services.identity import get_role, require_owner

HEADERS = {
    "en": ["Date (BS)", "Date (AD)", "Time", "Type", "Details", "Category", "Customer / supplier", "Payment",
           "Discount", "Total", "Status", "Void reason", "Bill number", "Entered by", "Entered via", "Note"],
    "ne": ["मिति (वि.सं.)", "मिति (ई.सं.)", "समय", "किसिम", "विवरण", "समूह", "ग्राहक / सप्लायर", "भुक्तानी",
           "छुट", "जम्मा", "अवस्था", "रद्दको कारण", "बिल नं.", "प्रविष्ट गर्ने", "माध्यम", "टिप्पणी"],
}
TYPES = {
    "en": {"sale": "Sale", "purchase": "Purchase", "income": "Other income", "expense": "Expense"},
    "ne": {"sale": "बिक्री", "purchase": "खरिद", "income": "अन्य आम्दानी", "expense": "खर्च"},
}
STATUS = {"en": {"posted": "Recorded", "voided": "Voided"}, "ne": {"posted": "दर्ता", "voided": "रद्द"}}
PAGE = 100


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    # Keep spreadsheet apps from running a cell as a formula.
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


async def transactions_csv(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, bs_year: int, bs_month: int, language: str
) -> tuple[str, bytes]:
    require_owner(await get_role(db, user, business_id))
    try:
        first, last = bs_calendar.month_range(bs_year, bs_month)
    except bs_calendar.OutOfRange as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "invalid_period", "message": str(exc)}
        ) from None
    lang = language if language in HEADERS else "en"

    rows: list[TransactionOut] = []
    cursor: str | None = None
    while True:
        page = await bookkeeping.list_transactions(
            db, user, business_id, from_date=first, to_date=last, status_filter="all", limit=PAGE, cursor=cursor
        )
        rows += page.items
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    rows.reverse()  # oldest first, as in a ledger

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADERS[lang])
    for tx in rows:
        local = tx.occurred_at.astimezone(bs_calendar.NEPAL_TZ)
        writer.writerow(
            [_cell(v) for v in (
                tx.occurred_bs,
                local.date().isoformat(),
                local.strftime("%H:%M"),
                TYPES[lang].get(tx.type, tx.type),
                tx.description,
                tx.category,
                tx.party_name,
                tx.payment_method,
                tx.discount_amount,
                tx.total_amount,
                STATUS[lang].get(tx.status, tx.status),
                tx.void_reason,
                tx.bill_number,
                tx.created_by_name,
                tx.created_via,
                tx.note,
            )]
        )
    month = f"{bs_year}-{bs_month:02d}"
    return f"transactions-{month}.csv", ("﻿" + out.getvalue()).encode("utf-8")


