// The walk through the alerts to confirm: which alerts were read, which are in line, and what each was answered.

import type { ApiShelfEvent, ShelfVerdict } from "./api-types";

type Alert = Pick<ApiShelfEvent, "store_id" | "event_key" | "verdict">;
/** Answers given on this page, by changeId: ahead of a list read before them. */
type Given = Record<string, ShelfVerdict>;

export const changeId = (e: Pick<ApiShelfEvent, "store_id" | "event_key">): string => `${e.store_id}|${e.event_key}`;

/** The newest page and the older ones read after it, an alert once: new alerts move the border between pages. */
export function mergeAlerts<T extends Alert>(newest: T[], older: T[][]): T[] {
  const byId = new Map<string, T>();
  for (const item of [newest, ...older].flat()) if (!byId.has(changeId(item))) byId.set(changeId(item), item);
  return [...byId.values()];
}

export const withAnswers = <T extends Alert>(items: T[], given: Given): T[] =>
  items.map((item) => ({ ...item, verdict: given[changeId(item)] ?? item.verdict }));

/** Alerts answered right or wrong: the ones a share is made of. */
export const answeredCount = (items: Alert[]): number => items.filter((i) => i.verdict === "right" || i.verdict === "wrong").length;

/** The queue with the waiting alerts it does not hold yet at its end; null when there is none. */
export function joinQueue<T extends Alert>(queue: T[], waiting: T[]): T[] | null {
  const held = new Set(queue.map(changeId));
  const added = waiting.filter((w) => !held.has(changeId(w)));
  return added.length ? [...queue, ...added] : null;
}

/** The answer of the open alert: given here, else in the newest list (a teammate's), else as it was opened. */
export function latestVerdict(open: Alert, given: Given, latest: Alert[]): ShelfVerdict | undefined {
  const id = changeId(open);
  return given[id] ?? latest.find((i) => changeId(i) === id)?.verdict ?? open.verdict;
}
