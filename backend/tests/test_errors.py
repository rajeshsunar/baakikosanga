"""Mapping of errors raised by the SQL functions in migration 0002."""

import pytest
from sqlalchemy.exc import DBAPIError

from app.core.errors import http_error_from_db


def db_error(message: str) -> DBAPIError:
    return DBAPIError("select ...", {}, Exception(message))


@pytest.mark.parametrize(
    ("message", "status"),
    [
        ("<class 'asyncpg.exceptions.RaiseError'>: already_member", 409),
        ("<class 'asyncpg.exceptions.RaiseError'>: forbidden", 403),
        ("<class 'asyncpg.exceptions.RaiseError'>: user_not_found", 404),
        ("<class 'asyncpg.exceptions.RaiseError'>: cannot_change_owner", 409),
        ("<class 'asyncpg.exceptions.RaiseError'>: not_authenticated", 401),
    ],
)
def test_known_errors_map_to_http(message: str, status: int) -> None:
    mapped = http_error_from_db(db_error(message))
    assert mapped is not None and mapped.status_code == status


def test_unknown_error_is_not_swallowed() -> None:
    assert http_error_from_db(db_error("deadlock detected")) is None
