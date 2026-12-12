from fastapi import APIRouter

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.identity import MeOut, UserOut, UserUpdate
from app.services import identity

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeOut)
async def read_me(user: CurrentUser, db: UserDB) -> MeOut:
    """The signed-in user's profile and their business (null until onboarding)."""
    return await identity.get_me(db, user)


@router.patch("", response_model=UserOut)
async def update_me(data: UserUpdate, user: CurrentUser, db: UserDB) -> UserOut:
    return await identity.update_me(db, user, data)
