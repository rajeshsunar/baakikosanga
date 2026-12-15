"""Customer credit (udhaaro / बाँकी): customers, credit given, payments received.

Owner and staff keep the credit book; voiding an entry is owner-only.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, status

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.credit import CreditEntryCreate, CreditVoidIn, CustomerDetailOut, CustomerIn, CustomerList
from app.services import credit

router = APIRouter(prefix="/businesses/{business_id}", tags=["credit"])


@router.get("/customers", response_model=CustomerList)
async def list_customers(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    q: Annotated[str | None, Query(max_length=60, description="Name or phone contains")] = None,
) -> CustomerList:
    """Who owes most first."""
    return await credit.list_customers(db, user, business_id, q)


@router.post("/customers", response_model=CustomerDetailOut, status_code=status.HTTP_201_CREATED)
async def create_customer(business_id: uuid.UUID, data: CustomerIn, user: CurrentUser, db: UserDB) -> CustomerDetailOut:
    return await credit.create_customer(db, user, business_id, data)


@router.get("/customers/{customer_id}", response_model=CustomerDetailOut)
async def read_customer(
    business_id: uuid.UUID, customer_id: uuid.UUID, user: CurrentUser, db: UserDB
) -> CustomerDetailOut:
    return await credit.get_customer(db, user, business_id, customer_id)


@router.patch("/customers/{customer_id}", response_model=CustomerDetailOut)
async def update_customer(
    business_id: uuid.UUID, customer_id: uuid.UUID, data: CustomerIn, user: CurrentUser, db: UserDB
) -> CustomerDetailOut:
    """Details only; the credit history never changes."""
    return await credit.update_customer(db, user, business_id, customer_id, data)


@router.post(
    "/customers/{customer_id}/entries", response_model=CustomerDetailOut, status_code=status.HTTP_201_CREATED
)
async def record_entry(
    business_id: uuid.UUID,
    customer_id: uuid.UUID,
    data: CreditEntryCreate,
    user: CurrentUser,
    db: UserDB,
    idempotency_key: Annotated[
        uuid.UUID,
        Header(alias="Idempotency-Key", description="A new UUID per save; a retry returns the same entry."),
    ],
) -> CustomerDetailOut:
    """Credit given (adds to what they owe) or a payment received (reduces it;
    never more than they owe)."""
    return await credit.record_entry(db, user, business_id, customer_id, data, idempotency_key)


@router.post("/credit-entries/{entry_id}/void", response_model=CustomerDetailOut)
async def void_entry(
    business_id: uuid.UUID, entry_id: uuid.UUID, data: CreditVoidIn, user: CurrentUser, db: UserDB
) -> CustomerDetailOut:
    """Owner only. An entry from a credit sale is voided by voiding the sale."""
    return await credit.void_entry(db, user, business_id, entry_id, data.reason)
