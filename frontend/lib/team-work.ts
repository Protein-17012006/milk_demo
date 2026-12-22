// The team's waiting work under one name each: readings to check, frames to label, alerts to confirm. Home lists the
// three; Category, Label and the Dashboard say the one that is done there. Viewers have none.

import { count } from "./format.ts";
import { CHANGES_HREF, CHECK_HREF, LABEL_HREF } from "./links.ts";

/** Alerts are counted over the last 14 days, whatever the Dashboard's filters say, and at most this many are read. */
export const ALERTS_QUERY = { days: 14, kind: "alerts", limit: 200 } as const;

/** more: older alerts exist past the ones counted. */
export interface AlertCount {
  n: number;
  more: boolean;
}

/** The review queue's statuses once somebody has answered: right, wrong, unsure, not one of ours. */
const ANSWERED = new Set(["Đã xác nhận", "Đã sửa", "Không chắc", "Không phải hàng mình"]);

export const readingsText = (n: number): string => `${count(n, "reading")} to check`;
export const framesText = (n: number): string => `${count(n, "frame")} to label`;
export const alertsText = ({ n, more }: AlertCount): string => (more ? `${n}+ alerts to confirm` : `${count(n, "alert")} to confirm`);

/** Readings a person can still judge, newest first: not answered yet, and their photo is kept. */
export function readingsToCheck<T extends { status: string; capture_timestamp: string; frame_presigned_url: string | null }>(items: T[]): T[] {
  return items
    .filter((i) => !ANSWERED.has(i.status) && i.frame_presigned_url)
    .sort((a, b) => b.capture_timestamp.localeCompare(a.capture_timestamp));
}

/** Alerts nobody has answered; a restock is good news, not an alert. */
export function alertsToConfirm<T extends { type: string; verdict?: string }>(items: T[]): T[] {
  return items.filter((i) => i.type !== "RESTOCKED" && !i.verdict);
}

export interface WaitingRow {
  key: "readings" | "frames" | "alerts";
  n: string;
  text: string;
  href: string;
}

/** Home's rows. A count of 0 has no row. A dash where the number is not known (not read yet, the read failed, or only
 * alerts older than the ones counted are left): the row still opens its page. */
export function waitingRows(c: { readings: number | null; frames: number | null; alerts: AlertCount | null }): WaitingRow[] {
  const row = (key: WaitingRow["key"], n: number | null, text: (n: number) => string, href: string, more = false): WaitingRow[] => {
    if (n === 0) return [];
    const words = text(n ?? 2).replace(/^\S+ /, "");
    return [{ key, n: n === null ? "—" : `${n.toLocaleString("en-US")}${more ? "+" : ""}`, text: words, href }];
  };
  return [
    ...row("readings", c.readings, readingsText, CHECK_HREF),
    ...row("frames", c.frames, framesText, LABEL_HREF),
    ...row("alerts", c.alerts && (c.alerts.n > 0 || !c.alerts.more) ? c.alerts.n : null, (n) => alertsText({ n, more: false }), CHANGES_HREF, c.alerts?.more),
  ];
}
