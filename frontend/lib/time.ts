// Times as every page writes them: "16:40" today, "16:40, 18 Dec" on another day, and how long ago that was.
// The API sends ISO text on the store's clock (UTC+7); days are counted on that clock, wherever the browser is.

const ICT_OFFSET_MS = 7 * 3_600_000;
const DAY_MS = 86_400_000;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const ictStamp = (moment: Date) => new Date(moment.getTime() + ICT_OFFSET_MS).toISOString();

/** The UTC+7 day of a moment: "2026-12-23". */
export const ictDay = (moment: Date): string => ictStamp(moment).slice(0, 10);

/** The UTC+7 time of day of a moment: "05:30". */
export const ictClock = (moment: Date): string => ictStamp(moment).slice(11, 16);

/** "18 Dec" for "2026-12-18", or for a whole timestamp of that day. */
export const dayText = (day: string): string => `${Number(day.slice(8, 10))} ${MONTHS[Number(day.slice(5, 7)) - 1]}`;

/** "16:40" for a time of today, "16:40, 18 Dec" for another day. at: ISO in UTC+7, as the API writes it. */
export function timeText(at: string, now: Date): string {
  const clock = at.slice(11, 16);
  return at.slice(0, 10) === ictDay(now) ? clock : `${clock}, ${dayText(at)}`;
}

/** "just now", "3 min ago", "2 h ago" on the same day; before that days by the calendar: "yesterday", "5 days ago". */
export function ageText(at: string, now: Date): string {
  const days = Math.round((Date.parse(ictDay(now)) - Date.parse(at.slice(0, 10))) / DAY_MS);
  if (days === 1) return "yesterday";
  if (days > 1) return `${days} days ago`;
  const minutes = Math.floor((now.getTime() - Date.parse(at)) / 60_000);
  if (minutes < 1) return "just now";
  return minutes < 60 ? `${minutes} min ago` : `${Math.floor(minutes / 60)} h ago`;
}

/** A 5-minute bucket of the backend, "20261218-1515", as the ISO time the functions above read. */
export const bucketIso = (bucket: string): string =>
  `${bucket.slice(0, 4)}-${bucket.slice(4, 6)}-${bucket.slice(6, 8)}T${bucket.slice(9, 11)}:${bucket.slice(11, 13)}:00+07:00`;
