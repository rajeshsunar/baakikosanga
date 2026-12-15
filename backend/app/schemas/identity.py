"""Request/response schemas for users, businesses and members.

Validation mirrors the database CHECK constraints in migration 0002, so bad
input gets a clear 422 here instead of a database error.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

Language = Literal["ne", "en"]
Role = Literal["owner", "staff"]
BusinessType = Literal["kirana", "grocery", "restaurant", "hotel", "service", "other"]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
PanNumber = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{9}$")]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _normalise_phone(value: str) -> str:
    digits = value.replace(" ", "").replace("-", "")
    body = digits[1:] if digits.startswith("+") else digits
    if not body.isdigit() or not 7 <= len(body) <= 15:
        raise ValueError("Phone must be 7–15 digits, optionally starting with +")
    return digits


Phone = Annotated[str, AfterValidator(_normalise_phone)]


def _ten_digit_phone(value: str) -> str:
    digits = value.replace(" ", "").replace("-", "")
    if len(digits) != 10 or not digits.isdigit():
        raise ValueError("Phone must be exactly 10 digits")
    return digits


# The shop's phone: required, exactly 10 digits (e.g. 98XXXXXXXX).
BusinessPhone = Annotated[str, AfterValidator(_ten_digit_phone)]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Patch(_Input):
    """Partial update. Omitted fields are left alone; `null` clears a field —
    except fields listed in NOT_NULLABLE, which the database requires."""

    NOT_NULLABLE: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def reject_null_for_required(self) -> "_Patch":
        for field in self.NOT_NULLABLE:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be empty")
        return self


# ── users ───────────────────────────────────────────────────────────


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    full_name: str | None
    phone: str | None
    preferred_language: Language


class UserUpdate(_Patch):
    NOT_NULLABLE: ClassVar[tuple[str, ...]] = ("preferred_language",)

    full_name: Name | None = None
    phone: Phone | None = None
    preferred_language: Language | None = None


# ── businesses ──────────────────────────────────────────────────────


class BusinessCreate(_Input):
    name: Name
    name_ne: Name | None = None
    pan_number: PanNumber | None = None
    address: Address | None = None
    phone: BusinessPhone
    business_type: BusinessType = "other"


class BusinessUpdate(_Patch):
    NOT_NULLABLE: ClassVar[tuple[str, ...]] = ("name", "phone", "business_type", "default_low_stock_threshold")

    name: Name | None = None
    name_ne: Name | None = None
    pan_number: PanNumber | None = None
    address: Address | None = None
    phone: BusinessPhone | None = None
    business_type: BusinessType | None = None
    default_low_stock_threshold: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=3)] | None = None


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    name_ne: str | None
    pan_number: str | None
    address: str | None
    phone: str | None
    business_type: BusinessType
    # Serialised as a string so the frontend never turns it into a float.
    default_low_stock_threshold: Annotated[Decimal, Field(json_schema_extra={"type": "string"})]
    created_at: datetime
    updated_at: datetime


class MembershipOut(BaseModel):
    business: BusinessOut
    role: Role


class MeOut(BaseModel):
    user: UserOut
    membership: MembershipOut | None


# ── members ─────────────────────────────────────────────────────────


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str | None
    full_name: str | None
    role: Role
    is_active: bool
    joined_at: datetime


class MemberAdd(_Input):
    email: EmailStr


class InviteOut(BaseModel):
    """Staff added by email who hasn't signed up yet; they join on first sign-in."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    invited_at: datetime = Field(validation_alias="created_at")
    status: Literal["invited"] = "invited"


class MemberUpdate(_Input):
    is_active: bool
