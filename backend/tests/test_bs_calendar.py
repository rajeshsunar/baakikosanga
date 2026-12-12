"""Bikram Sambat conversion (D16).

Reference dates are BS New Years as officially observed; the table itself was
cross-checked against two published packages (see app/core/bs_calendar.py).
"""

import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.core import bs_calendar
from app.core.bs_calendar import BSDate, OutOfRange, month_range, to_ad, to_bs

FRONTEND_TABLE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "bs-calendar.ts"


@pytest.mark.parametrize(
    ("ad", "bs"),
    [
        (date(2006, 4, 14), BSDate(2063, 1, 1)),
        (date(2024, 4, 13), BSDate(2081, 1, 1)),
        (date(2025, 4, 14), BSDate(2082, 1, 1)),
        (date(2026, 4, 14), BSDate(2083, 1, 1)),
        (date(2025, 4, 13), BSDate(2081, 12, 31)),  # last day of 2081 (Chaitra has 31 days)
        (date(2026, 12, 13), BSDate(2083, 8, 27)),
    ],
)
def test_known_dates(ad: date, bs: BSDate) -> None:
    assert to_bs(ad) == bs
    assert to_ad(bs.year, bs.month, bs.day) == ad


def test_every_supported_day_round_trips_and_is_consecutive() -> None:
    day, previous = bs_calendar.FIRST_AD, None
    while day <= bs_calendar.LAST_AD:
        bs = to_bs(day)
        assert to_ad(bs.year, bs.month, bs.day) == day
        if previous is not None:
            assert bs > previous
        previous, day = bs, day + timedelta(days=1)
    assert previous == BSDate(bs_calendar.LAST_YEAR, 12, bs_calendar.MONTH_DAYS[bs_calendar.LAST_YEAR][11])


def test_month_range_covers_the_month() -> None:
    first, last = month_range(2083, 8)
    assert (first, last) == (date(2026, 11, 17), date(2026, 12, 15))
    assert to_bs(first) == BSDate(2083, 8, 1) and to_bs(last + timedelta(days=1)) == BSDate(2083, 9, 1)


def test_month_lengths_are_plausible() -> None:
    for year, months in bs_calendar.MONTH_DAYS.items():
        assert len(months) == 12 and all(29 <= m <= 32 for m in months), year
        assert 365 <= sum(months) <= 366, year


@pytest.mark.parametrize("call", [lambda: to_bs(date(2006, 4, 13)), lambda: to_bs(date(2030, 4, 14)),
                                  lambda: to_ad(2062, 1, 1), lambda: to_ad(2083, 13, 1), lambda: to_ad(2083, 8, 31)])
def test_out_of_range(call) -> None:
    with pytest.raises(OutOfRange):
        call()


@pytest.mark.skipif(not FRONTEND_TABLE.exists(), reason="frontend not checked out")
def test_frontend_table_matches_backend() -> None:
    source = FRONTEND_TABLE.read_text(encoding="utf-8")
    rows = re.findall(r"\[([\d,\s]+)\],\s*//\s*(\d{4})", source)
    frontend = {int(year): tuple(int(n) for n in days.split(",")) for days, year in rows}
    assert frontend == bs_calendar.MONTH_DAYS
    assert f"FIRST_YEAR = {bs_calendar.FIRST_YEAR}" in source and f"LAST_YEAR = {bs_calendar.LAST_YEAR}" in source
    assert f'ANCHOR_AD = "{bs_calendar.ANCHOR_AD.isoformat()}"' in source
