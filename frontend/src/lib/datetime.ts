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
