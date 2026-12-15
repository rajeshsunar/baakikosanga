"""Users, businesses and membership — business rules for Phase 2.

Every function takes a session that is already running as the signed-in
user (app/database/dependencies.py), so Postgres RLS applies underneath.
The explicit membership and role checks here are the first wall; RLS is
the second.
"""

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import column, insert, select, table, text, update
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import http_error_from_db
from app.core.security import AuthenticatedUser
from app.models import Business, BusinessMember, StaffInvite, User
from app.schemas.identity import (
    BusinessCreate,
    BusinessOut,
    BusinessUpdate,
    InviteOut,
    MemberOut,
    MembershipOut,
    MeOut,
    Role,
    UserOut,
    UserUpdate,
)

# audit_log has no ORM model; a typed table reference is enough to insert.
audit_log = table(
    "audit_log",
    column("business_id", UUID(as_uuid=True)),
    column("actor_user_id", UUID(as_uuid=True)),
    column("action"),
    column("entity_type"),
    column("entity_id", UUID(as_uuid=True)),
    column("before", JSONB),
    column("after", JSONB),
    column("channel"),
)


async def _call(db: AsyncSession, sql: str, params: dict[str, Any]) -> Any:
    """Run one of our SECURITY DEFINER functions, mapping its errors to HTTP."""
    try:
        return (await db.execute(text(sql), params)).mappings().one()
    except DBAPIError as exc:
        mapped = http_error_from_db(exc)
        if mapped is None:
            raise
        raise mapped from None


# ── me ──────────────────────────────────────────────────────────────


async def _load_user(db: AsyncSession, user: AuthenticatedUser) -> User:
    profile = await db.get(User, user.id, populate_existing=True)
    if profile is None:
        # The on_auth_user_created trigger creates this row at sign-up; a
        # missing row means the account predates migration 0002.
        raise HTTPException(status.HTTP_409_CONFLICT, "Profile not found for this account")
    return profile


async def _membership_row(db: AsyncSession, user: AuthenticatedUser) -> Any:
    return (
        await db.execute(
            select(Business, BusinessMember.role)
            .join(BusinessMember, BusinessMember.business_id == Business.id)
            .where(BusinessMember.user_id == user.id, BusinessMember.is_active)
            .order_by(BusinessMember.created_at)
            .limit(1)
        )
    ).first()


async def get_me(db: AsyncSession, user: AuthenticatedUser) -> MeOut:
    profile = await _load_user(db, user)
    row = await _membership_row(db, user)
    if row is None:
        # Staff added by email before they signed up join here, on first sign-in.
        joined = (await db.execute(text("select public.claim_staff_invite()"))).scalar_one()
        if joined is not None:
            row = await _membership_row(db, user)
    membership = MembershipOut(business=BusinessOut.model_validate(row[0]), role=row[1]) if row else None
    return MeOut(user=UserOut.model_validate(profile), membership=membership)


async def update_me(db: AsyncSession, user: AuthenticatedUser, data: UserUpdate) -> UserOut:
    changes = data.model_dump(exclude_unset=True)
    if changes:
        await db.execute(update(User).where(User.id == user.id).values(**changes))
    return UserOut.model_validate(await _load_user(db, user))


# ── businesses ──────────────────────────────────────────────────────


async def create_business(db: AsyncSession, data: BusinessCreate) -> BusinessOut:
    row = await _call(
        db,
        "select * from public.create_business(:name, :name_ne, :pan_number, :address, :phone, :business_type)",
        data.model_dump(),
    )
    return BusinessOut.model_validate(dict(row))


async def get_role(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID) -> Role:
    """The caller's role in a business. 404 (not 403) when they aren't a
    member, so the API never confirms that another business exists."""
    role = await db.scalar(
        select(BusinessMember.role).where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == user.id,
            BusinessMember.is_active,
        )
    )
    if role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Business not found")
    return role


def require_owner(role: Role) -> None:
    if role != "owner":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Only the business owner can do this"},
        )


async def get_business(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID) -> BusinessOut:
    await get_role(db, user, business_id)
    business = await db.get(Business, business_id, populate_existing=True)
    if business is None:  # pragma: no cover — get_role and RLS agree
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Business not found")
    return BusinessOut.model_validate(business)


async def update_business(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, data: BusinessUpdate
) -> BusinessOut:
    require_owner(await get_role(db, user, business_id))
    before = await get_business(db, user, business_id)

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        return before

    await db.execute(update(Business).where(Business.id == business_id).values(**changes))
    after = await get_business(db, user, business_id)
    await db.execute(
        insert(audit_log).values(
            business_id=business_id,
            actor_user_id=user.id,
            action="update",
            entity_type="business",
            entity_id=business_id,
            before=before.model_dump(mode="json"),
            after=after.model_dump(mode="json"),
        )
    )
    return after


# ── members ─────────────────────────────────────────────────────────


async def list_members(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID) -> list[MemberOut]:
    await get_role(db, user, business_id)
    rows = await db.execute(
        select(BusinessMember, User.email, User.full_name)
        .join(User, User.id == BusinessMember.user_id)
        .where(BusinessMember.business_id == business_id)
        .order_by(BusinessMember.role.desc(), BusinessMember.created_at)  # owner first
    )
    return [
        MemberOut(
            user_id=member.user_id,
            email=email,
            full_name=full_name,
            role=member.role,
            is_active=member.is_active,
            joined_at=member.created_at,
        )
        for member, email, full_name in rows
    ]


async def _member_out(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, user_id: uuid.UUID) -> MemberOut:
    for member in await list_members(db, user, business_id):
        if member.user_id == user_id:
            return member
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")  # pragma: no cover


async def add_staff_member(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, email: str
) -> MemberOut | InviteOut:
    """Existing account → staff now. No account yet → a pending invite they
    claim on first sign-in with this (confirmed) email."""
    require_owner(await get_role(db, user, business_id))
    row = await _call(
        db,
        "select * from public.add_staff_member(:business_id, :email)",
        {"business_id": business_id, "email": email},
    )
    if row["user_id"] is not None:
        return await _member_out(db, user, business_id, row["user_id"])
    invite = (
        await db.execute(
            select(StaffInvite).where(
                StaffInvite.business_id == business_id, StaffInvite.email == email.strip().lower()
            )
        )
    ).scalar_one()
    return InviteOut.model_validate(invite)


async def list_invites(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID) -> list[InviteOut]:
    require_owner(await get_role(db, user, business_id))
    rows = await db.execute(
        select(StaffInvite).where(StaffInvite.business_id == business_id).order_by(StaffInvite.created_at)
    )
    return [InviteOut.model_validate(invite) for invite in rows.scalars()]


async def cancel_invite(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, invite_id: uuid.UUID) -> None:
    require_owner(await get_role(db, user, business_id))
    invite = (
        await db.execute(
            select(StaffInvite).where(StaffInvite.business_id == business_id, StaffInvite.id == invite_id)
        )
    ).scalar_one_or_none()
    if invite is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found")
    await db.execute(
        insert(audit_log).values(
            business_id=business_id,
            actor_user_id=user.id,
            action="cancel_invite",
            entity_type="staff_invite",
            entity_id=invite.id,
            before={"email": invite.email, "created_at": invite.created_at.isoformat()},
            channel="manual",
        )
    )
    await db.delete(invite)


async def set_member_active(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, member_user_id: uuid.UUID, active: bool
) -> MemberOut:
    require_owner(await get_role(db, user, business_id))
    await _call(
        db,
        "select * from public.set_member_active(:business_id, :user_id, :active)",
        {"business_id": business_id, "user_id": member_user_id, "active": active},
    )
    return await _member_out(db, user, business_id, member_user_id)
