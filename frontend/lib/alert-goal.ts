// Which alerts the team is asked about, in which order, and when the answers are enough: one rule for Label, where they are
// answered, and for Home, which says how many are missing. The aim is a handful of answers, never an empty list.

import { changeTime, isAlert } from "./changes.ts";
import { ictDay } from "./time.ts";
import type { ApiShelfEvent, ApiShelfEventsResponse } from "./api-types";

/** Answers, right or wrong, before anybody says how often alerts are right (ALERT_MIN_VERIFIED of the backend). */
export const GOAL = 10;

const WINDOW_DAYS = 14;
/** The API keeps a change for this many days. */
const KEPT_DAYS = 90;
const DAY_MS = 24 * 60 * 60_000;

/** For how many days to ask, so that the answer holds the 14 days that end with the camera's last reading (readAt, ISO): with
 * the camera off the alerts stay, and do not run out day by day while nobody answers them. */
export function alertDays(readAt: string | null, now: Date): number {
  const read = Date.parse(readAt ?? "");
  if (Number.isNaN(read)) return WINDOW_DAYS;
  const since = (Date.parse(ictDay(now)) - Date.parse(ictDay(new Date(read)))) / DAY_MS;
  return Math.min(KEPT_DAYS, WINDOW_DAYS + Math.max(0, since));
}

export const alertsQuery = (days: number) => ({ days, kind: "alerts", limit: 200 }) as const;

/** The newest alerts of the window of time and, while answers are missing, the older pages too, one after the other: with
 * more alerts than a page holds, the answered ones move past the first page and the team would be asked for them again.
 * next_cursor is that of the last page read. */
export async function readAlerts(
  read: (query: ReturnType<typeof alertsQuery> & { cursor?: string }) => Promise<ApiShelfEventsResponse>,
  days: number
): Promise<ApiShelfEventsResponse> {
  let page = await read(alertsQuery(days));
  const items = [...page.items];
  while (page.next_cursor && alertGoal(items, true).left > 0) {
    page = await read({ ...alertsQuery(days), cursor: page.next_cursor });
    items.push(...page.items);
  }
  return { items, next_cursor: page.next_cursor };
}

/** One alert of each product, then the next of each, newest first: ten answers then tell of every product, not of the one that
 * went low ten times on the last day. Order the answered ones too and leave them out afterwards, or a product comes up twice. */
export function askOrder<T extends Pick<ApiShelfEvent, "store_id" | "sku_id">>(newestFirst: T[]): T[] {
  const products = new Map<string, T[]>();
  for (const item of newestFirst) {
    const key = `${item.store_id}|${item.sku_id}`;
    products.set(key, [...(products.get(key) ?? []), item]);
  }
  const lists = [...products.values()];
  const rounds = Math.max(0, ...lists.map((list) => list.length));
  return Array.from({ length: rounds }, (_, round) => lists.flatMap((list) => list.slice(round, round + 1))).flat();
}

export interface AlertGoal {
  /** ask: answers are missing and there are alerts to ask about; done: enough answers; few: too few alerts to ever get there. */
  state: "ask" | "done" | "few";
  /** Right and wrong together; Unsure says nothing about how often alerts are right. */
  answered: number;
  right: number;
  /** Answers still missing. */
  left: number;
}

/** more: older alerts of the window exist past the ones given. */
export function alertGoal(items: Pick<ApiShelfEvent, "type" | "verdict">[], more: boolean): AlertGoal {
  const alerts = items.filter(isAlert);
  const count = (verdict: ApiShelfEvent["verdict"]) => alerts.filter((a) => a.verdict === verdict).length;
  const right = count("right");
  const answered = right + count("wrong");
  const left = Math.max(0, GOAL - answered);
  const state = left === 0 ? "done" : more || count(undefined) >= left ? "ask" : "few";
  return { state, answered, right, left };
}

/** What the window asks about an alert: the rule that raised it (backend/shelf.py: LOW_MAX, DEPLETED_DROP) as something the
 * photos can tell, and in which of the two to look. Yes is saved as right, No as wrong. */
export function alertQuestion(type: ApiShelfEvent["type"]): string {
  if (type === "OOS") return "In the After photo, is none left?";
  if (type === "DEPLETED") return "From Before to After, did it fall by 3 or more?";
  return "In the After photo, are only 1 or 2 left?";
}

/** The line under the two photos of the card: what happened, to which product, and when. */
export function alertLine(alert: Pick<ApiShelfEvent, "type" | "sku_name" | "at">, now: Date): string {
  const name = alert.sku_name;
  const happened = alert.type === "OOS" ? `${name} ran out` : alert.type === "DEPLETED" ? `The count of ${name} fell` : `${name} ran low`;
  return `${happened}, ${changeTime(alert, now)}`;
}

/** How far the answers are, on the card and in the window. free: asked for more after the ten, no goal to count towards. */
export const countText = (goal: Pick<AlertGoal, "answered">, free: boolean): string =>
  free ? `${goal.answered} answers` : `${goal.answered} of ${GOAL} answers`;

export const ALERTS_TITLE = "Are the alerts right?";
/** Said on the card, and by the window opened from its address: nobody is asked. */
export const TOO_FEW = `Too few alerts in the camera's last 14 days to say. It takes ${GOAL}.`;

/** What the window says when it has no alert to show: the result once the answers are in, else that there are none (left).
 * total: how many alerts the window of time holds. atStart: nothing was answered or walked past in this window yet. */
export function endWords(goal: AlertGoal, total: number, atStart = false): { title: string; note: string | null } {
  if (goal.state === "done") return { title: `${goal.right} of ${goal.answered} alerts were right.`, note: "From the camera's last 14 days." };
  if (total === 0) return { title: "No alerts to review.", note: null };
  if (atStart && goal.state === "few") return { title: ALERTS_TITLE, note: TOO_FEW };
  return { title: "No more alerts to review.", note: `${goal.answered} of ${GOAL} answers so far.` };
}
