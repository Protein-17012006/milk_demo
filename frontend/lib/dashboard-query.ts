// The choices of a page as the API's query string: period, category, store, kind of change, which page of a list.

export interface DashboardQuery {
  days?: number;
  storeId?: string;
  category?: string;
  kind?: string;
  limit?: number;
  cursor?: string;
  metric?: string;
}

/** "?days=14&category=Milk"; what is not set is left out. */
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
