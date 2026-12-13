"""PAN bills (Phase 5): issue for a sale, list, view, cancel, PDF.

Staff can issue and view bills (they record sales); cancelling is owner-only,
like voiding (Q4). No VAT (brief §4).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.bills import BillCreate, BillDetailOut, BillLanguage, BillPage, BillStatus, CancelIn, PaperSize
from app.services import bills

router = APIRouter(prefix="/businesses/{business_id}/bills", tags=["bills"])


@router.post("", response_model=BillDetailOut, status_code=status.HTTP_201_CREATED)
async def create_bill(business_id: uuid.UUID, data: BillCreate, user: CurrentUser, db: UserDB) -> BillDetailOut:
    """Bill an existing sale. A sale has at most one valid bill: a second
    attempt gets 409 `already_billed`, so retrying is safe."""
    return await bills.create_bill(db, user, business_id, data)


@router.get("", response_model=BillPage)
async def list_bills(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    fiscal_year: Annotated[str | None, Query(pattern=r"^[0-9]{4}/[0-9]{2}$")] = None,
    status_filter: Annotated[BillStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    cursor: Annotated[str | None, Query(max_length=100)] = None,
) -> BillPage:
    return await bills.list_bills(
        db, user, business_id, fiscal_year=fiscal_year, status_filter=status_filter, limit=limit, cursor=cursor
    )


@router.get("/{bill_id}", response_model=BillDetailOut)
async def read_bill(business_id: uuid.UUID, bill_id: uuid.UUID, user: CurrentUser, db: UserDB) -> BillDetailOut:
    return await bills.get_bill(db, user, business_id, bill_id)


@router.get(
    "/{bill_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}, 503: {"description": "PDF engine not installed"}},
)
async def read_bill_pdf(
    business_id: uuid.UUID,
    bill_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    lang: BillLanguage = "ne",
    paper: PaperSize = "a4",
) -> Response:
    filename, document = await bills.bill_pdf(db, user, business_id, bill_id, lang, paper)
    return Response(
        document,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"', "Cache-Control": "private, no-store"},
    )


@router.post("/{bill_id}/cancel", response_model=BillDetailOut)
async def cancel_bill(
    business_id: uuid.UUID, bill_id: uuid.UUID, data: CancelIn, user: CurrentUser, db: UserDB
) -> BillDetailOut:
    """Owner only. The bill keeps its number and is marked cancelled; the sale
    stays (void the sale separately if it didn't happen)."""
    return await bills.cancel_bill(db, user, business_id, bill_id, data.reason)
