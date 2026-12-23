// "Are the camera and the worker running?", answered from the time of a store's latest photo.
// A photo reaches the backend only when the camera, the hub and the worker all did their part, so a fresh one means
// the whole chain runs. None is normal for a while after closing (the hub is off at night), worth a look while the
// store is open, and after a day worth a look whatever the hour. The line never guesses a cause.

import { ageText, ictClock, timeText } from "./time.ts";

export type RunTone = "running" | "quiet" | "stopped" | "none";

export interface RunStatus {
  tone: RunTone;
  text: string;
}

/** The worker samples the stream every 5 minutes, so a photo within 15 minutes means it is running. */
export const RUNNING_WITHIN_MIN = 15;
const OLD_AFTER_MS = 24 * 3_600_000;
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;

const REREAD_MS = 5 * 60_000; // the worker sends a photo every 5 minutes

/** When an open page reads the stores again: after a save (round) and every five minutes, since the age of the last
 * photo grows with the clock and would call a working camera stopped. */
export function storesStamp(round: number, now: Date): string {
  return `${round}|${Math.floor(now.getTime() / REREAD_MS)}`;
}

/** What the latest photo of a store says about its camera, hub and worker. timestamp: ISO in UTC+7. */
export function runStatus(
  store: { last_capture_timestamp: string | null; open_time?: string | null; close_time?: string | null },
  now: Date
): RunStatus {
  const latest = store.last_capture_timestamp;
  const taken = latest ? Date.parse(latest) : NaN;
  if (!latest || Number.isNaN(taken)) return { tone: "none", text: "Camera and worker: no photo in the last 7 days" };

  const text = `Camera and worker: last photo ${timeText(latest, now)} (${ageText(latest, now)})`;
  const ageMs = Math.max(0, now.getTime() - taken);
  if (ageMs <= RUNNING_WITHIN_MIN * 60_000) return { tone: "running", text };
  if (ageMs > OLD_AFTER_MS) return { tone: "stopped", text };

  const open = store.open_time ?? "";
  const close = store.close_time ?? "";
  // hours that are missing, malformed or the wrong way round say nothing about "open now"
  const hoursKnown = HHMM.test(open) && HHMM.test(close) && open < close;
  const clock = ictClock(now);
  return { tone: hoursKnown && clock >= open && clock < close ? "stopped" : "quiet", text };
}
