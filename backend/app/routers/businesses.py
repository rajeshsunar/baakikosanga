import uuid

from fastapi import APIRouter, status

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.identity import (
    BusinessCreate,
    BusinessOut,
    BusinessUpdate,
    InviteOut,
    MemberAdd,
    MemberOut,
    MemberUpdate,
)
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


@router.post("/{business_id}/members", response_model=MemberOut | InviteOut, status_code=status.HTTP_201_CREATED)
async def add_member(business_id: uuid.UUID, data: MemberAdd, user: CurrentUser, db: UserDB) -> MemberOut | InviteOut:
    """Owner only. An existing account becomes staff at once (a member is
    returned); an email with no account yet gets an invite (status "invited")
    and joins as staff the first time it signs in."""
    return await identity.add_staff_member(db, user, business_id, data.email)


@router.get("/{business_id}/invites", response_model=list[InviteOut])
async def list_invites(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> list[InviteOut]:
    """Owner only. Staff added by email who haven't signed up yet."""
    return await identity.list_invites(db, user, business_id)


@router.delete("/{business_id}/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_invite(business_id: uuid.UUID, invite_id: uuid.UUID, user: CurrentUser, db: UserDB) -> None:
    """Owner only."""
    await identity.cancel_invite(db, user, business_id, invite_id)


@router.patch("/{business_id}/members/{member_user_id}", response_model=MemberOut)
async def update_member(
    business_id: uuid.UUID, member_user_id: uuid.UUID, data: MemberUpdate, user: CurrentUser, db: UserDB
) -> MemberOut:
    """Owner only. Deactivate or reactivate a staff member."""
    return await identity.set_member_active(db, user, business_id, member_user_id, data.is_active)
