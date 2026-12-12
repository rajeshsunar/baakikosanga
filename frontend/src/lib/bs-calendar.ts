/**
 * Bikram Sambat (BS) ⇄ Gregorian (AD) dates — decision D16.
 *
 * Month lengths come from the published calendar (two independent packages,
 * `nepali-datetime` on PyPI and `nepali-date-converter` on npm, agree on
 * 2063–2086). This table must match backend/app/core/bs_calendar.py exactly;
 * backend/tests/test_bs_calendar.py checks that.
 *
 * Dates here are plain calendar days ("YYYY-MM-DD"), never Date objects with
 * a time zone, so nothing shifts by a day in the browser.
 */

export const FIRST_YEAR = 2063;
export const LAST_YEAR = 2086;
/** 1 Baisakh 2063 BS. */
const ANCHOR_AD = "2006-04-14";

// prettier-ignore
const MONTH_DAYS: readonly (readonly number[])[] = [
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2063
  [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30], // 2064
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31], // 2065
  [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 29, 31], // 2066
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2067
  [31, 31, 32, 32, 31, 30, 30, 29, 30, 29, 30, 30], // 2068
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31], // 2069
  [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30], // 2070
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2071
  [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30], // 2072
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31], // 2073
  [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30], // 2074
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2075
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30], // 2076
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31], // 2077
  [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30], // 2078
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2079
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30], // 2080
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31], // 2081
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2082
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2083
  [31, 31, 32, 31, 31, 30, 30, 30, 29, 30, 30, 30], // 2084
  [31, 32, 31, 32, 30, 31, 30, 30, 29, 30, 30, 30], // 2085
  [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30], // 2086
];

export const BS_MONTHS_NE = ["बैशाख", "जेठ", "असार", "साउन", "भदौ", "असोज", "कात्तिक", "मंसिर", "पुस", "माघ", "फागुन", "चैत"] as const;
export const BS_MONTHS_EN = ["Baisakh", "Jestha", "Asar", "Shrawan", "Bhadra", "Asoj", "Kartik", "Mangsir", "Poush", "Magh", "Falgun", "Chaitra"] as const;

export interface BSDate {
  year: number;
  /** 1–12 */
  month: number;
  day: number;
}

const DAY_MS = 86_400_000;

/** Days since 1970-01-01 for a "YYYY-MM-DD" AD date (UTC arithmetic, no time zone). */
function dayNumber(isoDate: string): number {
  const [y, m, d] = isoDate.split("-").map(Number);
  return Date.UTC(y, m - 1, d) / DAY_MS;
}

function isoFromDayNumber(n: number): string {
  return new Date(n * DAY_MS).toISOString().slice(0, 10);
}

const ANCHOR = dayNumber(ANCHOR_AD);
const YEAR_START: number[] = [0];
for (const months of MONTH_DAYS) YEAR_START.push(YEAR_START[YEAR_START.length - 1] + months.reduce((a, b) => a + b, 0));

export const FIRST_AD = ANCHOR_AD;
export const LAST_AD = isoFromDayNumber(ANCHOR + YEAR_START[YEAR_START.length - 1] - 1);

export function inRange(year: number, month: number): boolean {
  return year >= FIRST_YEAR && year <= LAST_YEAR && month >= 1 && month <= 12;
}

export function monthDays(year: number, month: number): number {
  if (!inRange(year, month)) throw new RangeError(`BS ${year}-${month} is outside ${FIRST_YEAR}–${LAST_YEAR}`);
  return MONTH_DAYS[year - FIRST_YEAR][month - 1];
}

/** AD "YYYY-MM-DD" → BS, or null outside the supported years. */
export function toBS(isoDate: string): BSDate | null {
  let offset = dayNumber(isoDate) - ANCHOR;
  if (offset < 0 || offset >= YEAR_START[YEAR_START.length - 1]) return null;
  let index = 0;
  while (YEAR_START[index + 1] <= offset) index++;
  offset -= YEAR_START[index];
  let month = 0;
  while (offset >= MONTH_DAYS[index][month]) offset -= MONTH_DAYS[index][month++];
  return { year: FIRST_YEAR + index, month: month + 1, day: offset + 1 };
}

/** BS → AD "YYYY-MM-DD". */
export function toAD(year: number, month: number, day: number): string {
  if (day < 1 || day > monthDays(year, month)) throw new RangeError(`BS ${year}-${month} has no day ${day}`);
  const index = year - FIRST_YEAR;
  const offset = YEAR_START[index] + MONTH_DAYS[index].slice(0, month - 1).reduce((a, b) => a + b, 0) + day - 1;
  return isoFromDayNumber(ANCHOR + offset);
}

/** Parses the API's "YYYY-MM-DD" BS strings. */
export function parseBS(value: string): BSDate {
  const [year, month, day] = value.split("-").map(Number);
  return { year, month, day };
}

/** The previous / next BS month. */
export function shiftMonth(year: number, month: number, by: number): { year: number; month: number } {
  const index = year * 12 + (month - 1) + by;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

/** Adds days to an AD "YYYY-MM-DD" date. */
export function addDays(isoDate: string, days: number): string {
  return isoFromDayNumber(dayNumber(isoDate) + days);
}
