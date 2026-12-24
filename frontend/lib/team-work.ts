// The team's waiting work: the frames to label and the answers still missing about alerts. Home lists the two, each with
// what it is for. Viewers have none.

import { ALERTS_HREF, LABEL_HREF } from "./links.ts";
import type { AlertGoal } from "./alert-goal";

export interface WaitingRow {
  key: "frames" | "alerts";
  n: string;
  text: string;
  /** What the work is for. */
  why: string;
  href: string;
}

/** Home's rows. Nothing to do has no row: no frame waiting, or enough answers, or too few alerts to ask about. A dash where
 * the number is not known (not read yet, or the read failed): the row still opens its page. */
export function waitingRows(c: { frames: number | null; alerts: AlertGoal | null }): WaitingRow[] {
  const row = (key: WaitingRow["key"], n: number | null, one: string, many: string, why: string, href: string): WaitingRow[] =>
    n === 0 ? [] : [{ key, n: n === null ? "—" : n.toLocaleString("en-US"), text: n === 1 ? one : many, why, href }];
  const missing = c.alerts && (c.alerts.state === "ask" ? c.alerts.left : 0);
  return [
    ...row("frames", c.frames, "frame to label", "frames to label", "to see how well the camera reads the shelf", LABEL_HREF),
    ...row("alerts", missing, "past alert to review", "past alerts to review", "to see how often alerts are right", ALERTS_HREF),
  ];
}
