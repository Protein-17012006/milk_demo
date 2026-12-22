// What the pages not yet redrawn still take from the first Dashboard's words: the query of the API's filters, Home's
// line for a blocked number and Category's banner for a camera that cannot see the display.

import type { ApiDisplayStatus, BlockedReason } from "./api-types";

/** What a blocked card says, so the reader knows what to do. */
export function blockedText(reason: BlockedReason | string, storeName?: string): string {
  switch (reason) {
    case "no_hours":
      return storeName ? `Set opening hours for ${storeName} in Settings` : "Set the store's opening hours in Settings";
    case "no_expected":
      return "Choose this store's SKUs in Settings";
    case "no_checks":
      return "No checks in this period";
    case "no_previous":
      return "Needs the previous period's data to compare";
    default:
      return "No data yet";
  }
}

/** The time of day "HH:MM" of an ISO timestamp written in UTC+7. */
const clock = (iso: string) => iso.slice(11, 16);

/** One line for each camera that cannot see the display; null when every camera does. After captures out of order
 * `since` can come before `last_visible_at`, so the line starts at the later of the two. */
export function displayBanner(displays: ApiDisplayStatus[]): string | null {
  const lines = displays
    .filter((d) => !d.visible)
    .map((d) => {
      const last = d.last_visible_at;
      const since = d.since && last && last > d.since ? last : (d.since ?? last);
      const from = since ? ` since ${clock(since)}` : "";
      const tail = last ? `numbers below are from the last check at ${clock(last)}` : "there is no earlier check to show";
      return `${d.camera_id} cannot see the display${from} — ${tail}`;
    });
  return lines.length ? lines.join("\n") : null;
}

export interface DashboardQuery {
  days?: number;
  storeId?: string;
  category?: string;
  kind?: string;
  limit?: number;
  cursor?: string;
  metric?: string;
}

/** The Dashboard filters as a query string for the API; unset values are left out. */
export function dashboardQuery(q: DashboardQuery): string {
  const sp = new URLSearchParams();
  const pairs: [string, string | number | undefined][] = [
    ["metric", q.metric],
    ["days", q.days],
    ["store_id", q.storeId],
    ["category", q.category],
    ["kind", q.kind],
    ["limit", q.limit],
    ["cursor", q.cursor],
  ];
  for (const [key, value] of pairs) {
    if (value !== undefined && value !== "") sp.set(key, String(value));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}
