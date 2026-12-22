// When a part of a page reads the API again, and which of the answers still counts.

import { ictDay } from "./time.ts";

const SLOW_BEAT_MS = 30 * 60_000;

/** Numbers each read of a key; the function returned says whether no later read of that key has started since. */
export function readTurns(): (key: string) => () => boolean {
  const latest = new Map<string, number>();
  return (key) => {
    const turn = (latest.get(key) ?? 0) + 1;
    latest.set(key, turn);
    return () => latest.get(key) === turn;
  };
}

/** The Dashboard reads again when this changes. newReading: the time of a reading that came after the page opened,
 * "" until then. The day and the half hour move it when the camera sends nothing: "Today" and the open hours so far
 * depend on the clock. */
export const readStamp = (newReading: string, now: Date): string =>
  `${newReading}|${ictDay(now)}|${Math.floor(now.getTime() / SLOW_BEAT_MS)}`;
