import { BS_MONTHS_EN, BS_MONTHS_NE, parseBS, toBS, type BSDate } from "./bs-calendar";

/** Times are stored in UTC and always shown in Nepal time (UTC+05:45). */
const nepalTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kathmandu",
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
});

export function formatNepalDateTime(iso: string): string {
  return nepalTime.format(new Date(iso));
}

const nepalDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kathmandu", year: "numeric", month: "2-digit", day: "2-digit" });
const nepalClock = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kathmandu", hour: "numeric", minute: "2-digit", hour12: true });
const adDay = new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });

/** Today's date in Nepal as AD "YYYY-MM-DD" — the phone's own time zone doesn't matter. */
export function nepalToday(): string {
  return nepalDay.format(new Date());
}

/** The Nepal-time AD day of an instant. */
export function nepalDateOf(iso: string): string {
  return nepalDay.format(new Date(iso));
}

/** "3:45 pm" in Nepal time. */
export function formatNepalTime(iso: string): string {
  return nepalClock.format(new Date(iso));
}

/** BS date → { ne: "27 मंसिर 2083", en: "27 Mangsir 2083" } (Western digits, D6). */
export function formatBS(date: BSDate | string): { ne: string; en: string } {
  const bs = typeof date === "string" ? parseBS(date) : date;
  return {
    ne: `${bs.day} ${BS_MONTHS_NE[bs.month - 1]} ${bs.year}`,
    en: `${bs.day} ${BS_MONTHS_EN[bs.month - 1]} ${bs.year}`,
  };
}

export function formatBSMonth(year: number, month: number): { ne: string; en: string } {
  return { ne: `${BS_MONTHS_NE[month - 1]} ${year}`, en: `${BS_MONTHS_EN[month - 1]} ${year}` };
}

/** AD "YYYY-MM-DD" → "13 Dec 2026". */
export function formatAD(isoDate: string): string {
  return adDay.format(new Date(`${isoDate}T00:00:00Z`));
}

/** AD "YYYY-MM-DD" → BS label, or the AD date if outside the calendar. */
export function bsLabelOf(isoDate: string): { ne: string; en: string } {
  const bs = toBS(isoDate);
  return bs ? formatBS(bs) : { ne: isoDate, en: isoDate };
}
