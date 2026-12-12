"""Bikram Sambat (BS) ⇄ Gregorian (AD) dates — decision D16.

Shopkeepers think in BS months, so monthly totals follow BS months. BS month
lengths aren't computable by formula; they come from the published calendar.

Source of the table below: the month lengths of two independent published
packages — `nepali-datetime` 1.0.8.5 (PyPI) and `nepali-date-converter` 3.4.2
(npm). They agree on every year from 2063 to 2086 (they differ on 2062 and
2087), and both place 1 Baisakh 2081 on 13 Apr 2024 and 1 Baisakh 2082 on
14 Apr 2025. Years after the current one are projections by the calendar
committee and may need a correction once officially published.

The same table lives in frontend/src/lib/bs-calendar.ts; a test keeps them equal.
"""

from dataclasses import dataclass
from datetime import date, timedelta, timezone
from itertools import accumulate

# Nepal has been UTC+05:45, with no daylight saving, since 1986. Days and
# months are counted in Nepal time.
NEPAL_TZ = timezone(timedelta(hours=5, minutes=45), "Asia/Kathmandu")

FIRST_YEAR = 2063
LAST_YEAR = 2086
# 1 Baisakh 2063 BS.
ANCHOR_AD = date(2006, 4, 14)

MONTH_DAYS: dict[int, tuple[int, ...]] = {
    2063: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2064: (31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30),
    2065: (31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31),
    2066: (31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 29, 31),
    2067: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2068: (31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30),
    2069: (31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31),
    2070: (31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30),
    2071: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2072: (31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30),
    2073: (31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31),
    2074: (31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30),
    2075: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2076: (31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30),
    2077: (31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31),
    2078: (31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30),
    2079: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2080: (31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30),
    2081: (31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31),
    2082: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2083: (31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30),
    2084: (31, 31, 32, 31, 31, 30, 30, 30, 29, 30, 30, 30),
    2085: (31, 32, 31, 32, 30, 31, 30, 30, 29, 30, 30, 30),
    2086: (30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30),
}

MONTHS_NE = ("बैशाख", "जेठ", "असार", "साउन", "भदौ", "असोज", "कात्तिक", "मंसिर", "पुस", "माघ", "फागुन", "चैत")
MONTHS_EN = ("Baisakh", "Jestha", "Asar", "Shrawan", "Bhadra", "Asoj", "Kartik", "Mangsir", "Poush", "Magh", "Falgun", "Chaitra")

# Days from ANCHOR_AD to 1 Baisakh of each year.
_YEAR_START: dict[int, int] = dict(
    zip(range(FIRST_YEAR, LAST_YEAR + 2), accumulate((sum(MONTH_DAYS[y]) for y in MONTH_DAYS), initial=0), strict=True)
)

FIRST_AD = ANCHOR_AD
LAST_AD = ANCHOR_AD + timedelta(days=_YEAR_START[LAST_YEAR + 1] - 1)


class OutOfRange(ValueError):
    """Date outside the supported BS years."""


@dataclass(frozen=True, order=True)
class BSDate:
    year: int
    month: int  # 1–12
    day: int

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"


def month_days(year: int, month: int) -> int:
    if year not in MONTH_DAYS or not 1 <= month <= 12:
        raise OutOfRange(f"BS {year}-{month} is outside {FIRST_YEAR}–{LAST_YEAR}")
    return MONTH_DAYS[year][month - 1]


def to_ad(year: int, month: int, day: int) -> date:
    if not 1 <= day <= month_days(year, month):
        raise OutOfRange(f"BS {year}-{month} has no day {day}")
    offset = _YEAR_START[year] + sum(MONTH_DAYS[year][: month - 1]) + day - 1
    return ANCHOR_AD + timedelta(days=offset)


def to_bs(ad: date) -> BSDate:
    offset = (ad - ANCHOR_AD).days
    if not FIRST_AD <= ad <= LAST_AD:
        raise OutOfRange(f"{ad} is outside the supported BS calendar")
    year = FIRST_YEAR
    while _YEAR_START[year + 1] <= offset:
        year += 1
    offset -= _YEAR_START[year]
    month = 1
    for length in MONTH_DAYS[year]:
        if offset < length:
            break
        offset -= length
        month += 1
    return BSDate(year, month, offset + 1)


def month_range(year: int, month: int) -> tuple[date, date]:
    """First and last AD dates of a BS month (inclusive)."""
    first = to_ad(year, month, 1)
    return first, first + timedelta(days=month_days(year, month) - 1)
