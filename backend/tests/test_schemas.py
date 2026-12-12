"""Input validation mirrors the database constraints (migration 0002)."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.identity import BusinessCreate, BusinessUpdate, MemberAdd, UserUpdate


@pytest.mark.parametrize("pan", ["123456789", " 987654321 "])
def test_valid_pan(pan: str) -> None:
    assert BusinessCreate(name="Ram Kirana", pan_number=pan).pan_number == pan.strip()


@pytest.mark.parametrize("pan", ["12345678", "1234567890", "12345678A", "१२३४५६७८९"])
def test_invalid_pan_rejected(pan: str) -> None:
    with pytest.raises(ValidationError):
        BusinessCreate(name="Ram Kirana", pan_number=pan)


def test_name_required_and_trimmed() -> None:
    assert BusinessCreate(name="  राम किराना  ").name == "राम किराना"
    with pytest.raises(ValidationError):
        BusinessCreate(name="   ")


@pytest.mark.parametrize(("raw", "normalised"), [("9800000000", "9800000000"), ("+977 980-000-0000", "+9779800000000")])
def test_phone_normalised(raw: str, normalised: str) -> None:
    assert UserUpdate(phone=raw).phone == normalised


@pytest.mark.parametrize("phone", ["12345", "98000abc00", "++9779800000000"])
def test_bad_phone_rejected(phone: str) -> None:
    with pytest.raises(ValidationError):
        UserUpdate(phone=phone)


def test_unknown_fields_rejected() -> None:
    # A client must not be able to smuggle in e.g. created_by or role.
    with pytest.raises(ValidationError):
        BusinessCreate(name="Ram Kirana", created_by="someone-else")
    with pytest.raises(ValidationError):
        UserUpdate(role="owner")


def test_low_stock_threshold_is_exact_decimal() -> None:
    update = BusinessUpdate(default_low_stock_threshold="2.5")
    assert update.default_low_stock_threshold == Decimal("2.5")
    with pytest.raises(ValidationError):
        BusinessUpdate(default_low_stock_threshold="-1")


def test_member_email_validated() -> None:
    assert MemberAdd(email="staff@example.com").email == "staff@example.com"
    with pytest.raises(ValidationError):
        MemberAdd(email="not-an-email")


@pytest.mark.parametrize("field", ["name", "business_type", "default_low_stock_threshold"])
def test_required_business_fields_cannot_be_cleared(field: str) -> None:
    with pytest.raises(ValidationError):
        BusinessUpdate(**{field: None})


def test_optional_business_fields_can_be_cleared() -> None:
    update = BusinessUpdate(name_ne=None, pan_number=None)
    assert update.model_dump(exclude_unset=True) == {"name_ne": None, "pan_number": None}


def test_preferred_language_cannot_be_cleared() -> None:
    with pytest.raises(ValidationError):
        UserUpdate(preferred_language=None)
