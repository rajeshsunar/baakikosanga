import uuid

from fastapi import APIRouter, status

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.identity import BusinessCreate, BusinessOut, BusinessUpdate, MemberAdd, MemberOut, MemberUpdate
from app.services import identity

router = APIRouter(prefix="/businesses", tags=["businesses"])


@router.post("", response_model=BusinessOut, status_code=status.HTTP_201_CREATED)
async def create_business(data: BusinessCreate, user: CurrentUser, db: UserDB) -> BusinessOut:
    """Create the caller's business; the caller becomes its owner.
    409 if they already belong to a business (one per user in the MVP)."""
    return await identity.create_business(db, data)


@router.get("/{business_id}", response_model=BusinessOut)
async def read_business(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> BusinessOut:
    return await identity.get_business(db, user, business_id)


@router.patch("/{business_id}", response_model=BusinessOut)
async def update_business(business_id: uuid.UUID, data: BusinessUpdate, user: CurrentUser, db: UserDB) -> BusinessOut:
    """Owner only."""
    return await identity.update_business(db, user, business_id, data)


@router.get("/{business_id}/members", response_model=list[MemberOut])
async def list_members(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> list[MemberOut]:
    return await identity.list_members(db, user, business_id)


@router.post("/{business_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
async def add_member(business_id: uuid.UUID, data: MemberAdd, user: CurrentUser, db: UserDB) -> MemberOut:
    """Owner only. Adds an already-registered account as staff."""
    return await identity.add_staff_member(db, user, business_id, data.email)


@router.patch("/{business_id}/members/{member_user_id}", response_model=MemberOut)
async def update_member(
    business_id: uuid.UUID, member_user_id: uuid.UUID, data: MemberUpdate, user: CurrentUser, db: UserDB
) -> MemberOut:
    """Owner only. Deactivate or reactivate a staff member."""
    return await identity.set_member_active(db, user, business_id, member_user_id, data.is_active)
