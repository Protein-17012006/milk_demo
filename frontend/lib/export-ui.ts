// The CSV export: what the two files are, which days can be asked for, and what the panel says.
// Days are days of the store's clock (UTC+7), written YYYY-MM-DD. The backend keeps a reading for 7 days, so a range
// holds at most 7 days and cannot start earlier than 6 days ago.

import { count } from "./format.ts";
import { dayText, ictDay } from "./time.ts";

export type ExportKind = "cv-output" | "capture-log";

/** Both ends are included. */
export interface ExportRange {
  from: string;
  to: string;
}

/** The first line of the panel: which file it is and what one row of it is. */
export const EXPORT_FILES: Record<ExportKind, string> = {
  "capture-log": "Capture log: one row per photo",
  "cv-output": "Readings (CV Output): one row per product and photo",
};

export const EXPORT_MAX_DAYS = 7;

const DAY_MS = 86_400_000;

const shiftDay = (day: string, days: number) =>
  new Date(Date.parse(`${day}T00:00:00Z`) + days * DAY_MS).toISOString().slice(0, 10);

/** The oldest day that still has readings. */
export const earliestExportDay = (now: Date): string => shiftDay(ictDay(now), -(EXPORT_MAX_DAYS - 1));

/** Where the panel opens: on the day of the last reading (ISO, UTC+7), or why there is nothing to export. */
export function exportStart(now: Date, lastReading: string | null): { range: ExportRange | null; nothing: string | null } {
  if (!lastReading) return { range: null, nothing: "Nothing to export: there is no reading yet." };
  const day = lastReading.slice(0, 10);
  if (day < earliestExportDay(now)) {
    return { range: null, nothing: `Nothing to export: the last reading is of ${dayText(day)}.` };
  }
  return { range: { from: day, to: day }, nothing: null };
}

/** Why this range cannot be exported, or null when it can. A range that passes is at most EXPORT_MAX_DAYS long. */
export function exportRangeError(range: ExportRange, now: Date): string | null {
  const { from, to } = range;
  if (!from || !to) return "Choose the first and the last day.";
  if (from > to) return "The first day is after the last day.";
  if (to > ictDay(now)) return "The last day is in the future.";
  const earliest = earliestExportDay(now);
  if (from < earliest) return `Readings are kept for ${EXPORT_MAX_DAYS} days. Choose days from ${dayText(earliest)} on.`;
  return null;
}

/** The line shown once the file is on its way. rows: data rows in the file, the header not counted. */
export function exportDoneText(rows: number, { from, to }: ExportRange): string {
  const oneDay = from === to;
  if (rows === 0) {
    const when = oneDay ? `on ${dayText(to)}` : `from ${dayText(from)} to ${dayText(to)}`;
    return `No reading ${when}: the file has only its header row.`;
  }
  return `Downloaded ${count(rows, "row")} for ${oneDay ? dayText(to) : `${dayText(from)} to ${dayText(to)}`}.`;
}
