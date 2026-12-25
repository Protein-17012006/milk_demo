// When an open page reads the stores again: the age of the last photo grows with the clock.

const REREAD_MS = 5 * 60_000; // the worker sends a photo every 5 minutes

/** When an open page reads the stores again: after a save (round) and every five minutes, since the age of the last
 * photo grows with the clock and would call a working camera stopped. */
export function storesStamp(round: number, now: Date): string {
  return `${round}|${Math.floor(now.getTime() / REREAD_MS)}`;
}
