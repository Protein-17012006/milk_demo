// What is on the shelf now, product by product: the rows of the Dashboard's table, their totals and labels, the
// line that says when the numbers were read, and the legend of the shelf photo.
// The numbers are the latest reading of each product (GET /products), the same ones the Category page lists. The
// backend says which products are on the shelf plan and how each one's stock stands; nothing here recomputes that.
import type { ReliabilityBadge } from "./api-types";
import type { SeenAgain } from "./check-shelf";
import { count } from "./format.ts";
import type { Box } from "./frame-geometry";
import { timeText } from "./time.ts";

export type StockStatus = "OOS" | "LOW" | "IN_STOCK" | "NOT_IN_VIEW";

/** A plan product whose place is not in the camera's view: since when, and the last thing seen there. */
export interface NotInView {
  since: string;
  lastUnits: number | null;
  lastAt: string | null;
}

/** The fields of a GET /products item the table reads; an older backend leaves out the plan and the status. */
export interface ShelfNowInput {
  sku_id: string;
  sku_name: string;
  image_url?: string | null;
  pack_type?: string | null;
  unit_count: number;
  in_shelf_plan?: boolean;
  stock_status?: StockStatus | null;
  not_in_view?: { since: string; last_units: number | null; last_at: string | null } | null;
  reliability?: { badge: ReliabilityBadge } | null;
}

export interface ShelfNowRow {
  skuId: string;
  name: string;
  imageUrl: string | null;
  /** "Can" or "Box": the shape of the plain pack of a product without a picture. */
  packType: string | null;
  units: number;
  status: StockStatus;
  badge: ReliabilityBadge | null;
  /** Set when status is NOT_IN_VIEW; then units is the last reading, not today's stock. */
  notInView: NotInView | null;
  /** Set when the count is 0 (OOS) but the camera saw the product again just before the last reading: the page says "Check
   * the shelf". */
  check: SeenAgain | null;
  /** The same, and also when it saw it hours ago that day: only the sentence under the name tells it. */
  seen: SeenAgain | null;
}

const ATTENTION: Record<StockStatus, number> = { OOS: 0, LOW: 1, NOT_IN_VIEW: 2, IN_STOCK: 3 };

function shownUnits(r: ShelfNowRow): number {
  return r.status === "NOT_IN_VIEW" ? 0 : r.units;
}

/** Products of the shelf plan: out of stock first, then low, then not in view, then in stock; fewer units first
 * (a product not in view counts as none); then by name. seenOf: what the camera saw of a product after it had been
 * counted out (seenAgain). */
export function shelfNowRows<T extends ShelfNowInput>(products: T[], seenOf: (product: T) => SeenAgain | null = () => null): ShelfNowRow[] {
  return products
    .filter((p) => p.in_shelf_plan === true && p.stock_status != null)
    .map((p) => ({ p, seen: seenOf(p) }))
    .map(({ p, seen }) => ({
      skuId: p.sku_id,
      name: p.sku_name,
      imageUrl: p.image_url ?? null,
      packType: p.pack_type ?? null,
      units: p.unit_count,
      status: p.stock_status as StockStatus,
      badge: p.reliability?.badge ?? null,
      notInView:
        p.stock_status === "NOT_IN_VIEW" && p.not_in_view
          ? { since: p.not_in_view.since, lastUnits: p.not_in_view.last_units, lastAt: p.not_in_view.last_at }
          : null,
      check: seen?.lately ? seen : null,
      seen,
    }))
    .sort(
      (a, b) =>
        ATTENTION[a.status] - ATTENTION[b.status] || shownUnits(a) - shownUnits(b) || a.name.localeCompare(b.name)
    );
}

export interface ShelfNowSummary {
  products: number;
  units: number;
  /** Counted 0 and not seen since. */
  out: number;
  /** Counted 0, but the camera saw it again. */
  toCheck: number;
  low: number;
  /** Products whose place is not in view; their last readings are in no total. */
  notInView: number;
  inStock: number;
}

export function shelfNowSummary(rows: ShelfNowRow[]): ShelfNowSummary {
  return {
    products: rows.length,
    units: rows.reduce((sum, r) => sum + shownUnits(r), 0),
    out: rows.filter((r) => r.status === "OOS" && !r.check).length,
    toCheck: rows.filter((r) => r.check).length,
    low: rows.filter((r) => r.status === "LOW").length,
    notInView: rows.filter((r) => r.status === "NOT_IN_VIEW").length,
    inStock: rows.filter((r) => r.status === "IN_STOCK").length,
  };
}

export interface SummaryPart {
  key: "units" | "out" | "check" | "low" | "not-in-view" | "in-stock";
  n: number;
  text: string;
}

/** The line under the shelf's heading, in parts: "12 units", "1 out of stock", "1 low", "3 in stock". A count of 0 is
 * left out; when nothing needs a look it reads "9 units", "all 2 products in stock". */
export function summaryParts(s: ShelfNowSummary): SummaryPart[] {
  const parts: SummaryPart[] = [{ key: "units", n: s.units, text: count(s.units, "unit") }];
  if (s.out > 0) parts.push({ key: "out", n: s.out, text: `${s.out} out of stock` });
  if (s.toCheck > 0) parts.push({ key: "check", n: s.toCheck, text: `${s.toCheck} to check` });
  if (s.low > 0) parts.push({ key: "low", n: s.low, text: `${s.low} low` });
  if (s.notInView > 0) parts.push({ key: "not-in-view", n: s.notInView, text: `${s.notInView} not in view` });
  if (s.inStock > 0) {
    const all = s.inStock === s.products && s.products > 1;
    parts.push({ key: "in-stock", n: s.inStock, text: all ? `all ${s.inStock} products in stock` : `${s.inStock} in stock` });
  }
  return parts;
}

/** The products Home names: out of stock, low, or not in view. */
export const needsLook = (rows: ShelfNowRow[]): ShelfNowRow[] => rows.filter((r) => r.status !== "IN_STOCK");

/** The rows shown before "Show all": every product that needs a look (they come first), filled up to `most`. */
export const firstRows = (rows: ShelfNowRow[], most: number): ShelfNowRow[] =>
  rows.slice(0, Math.max(most, needsLook(rows).length));

/** The rows of the drawn shelf before "Show all": a short plan whole; of a long one every product that needs a look, or the
 * first five when none does. */
export function firstBays(rows: ShelfNowRow[], long: boolean): ShelfNowRow[] {
  if (!long) return rows;
  const look = needsLook(rows);
  return look.length > 0 ? look : rows.slice(0, 5);
}

/** No product of the list has a rating yet, so the list says it once above its rows. */
export const noneRated = (rows: ShelfNowRow[]): boolean => rows.length > 0 && rows.every((r) => r.badge === "insufficient");

const STATUS_LABELS = { OOS: "Out of stock", LOW: "Low", IN_STOCK: "In stock", NOT_IN_VIEW: "Not in view" } as const;

/** check: the count is 0, but the camera saw the product again since. */
export function stockStatusLabel(status: StockStatus, check = false): "Out of stock" | "Check the shelf" | "Low" | "In stock" | "Not in view" {
  return check && status === "OOS" ? "Check the shelf" : STATUS_LABELS[status];
}

/** "since 12:15 · last seen 6 at 12:10", "since 12:15 · was out of stock at 12:10", or just "since 12:15" when
 * nothing was seen there before. */
export function notInViewText(view: NotInView, now: Date): string {
  const since = `since ${timeText(view.since, now)}`;
  if (view.lastUnits === null || !view.lastAt) return since;
  const at = timeText(view.lastAt, now);
  return view.lastUnits === 0 ? `${since} · was out of stock at ${at}` : `${since} · last seen ${view.lastUnits} at ${at}`;
}

/** Outline colours that stay readable on a shelf photo; a ninth product starts over at the first. */
export const FRAME_COLORS = ["#FF4000", "#00C2FF", "#FFD400", "#7CFF00", "#FF4FD8", "#FFFFFF", "#9B6BFF", "#00FFB3"];

export interface FrameLegendItem {
  name: string;
  count: number;
  color: string;
  boxes: Box[];
}

/** One legend entry per product that has boxes in the frame, coloured in order from FRAME_COLORS. */
export function frameLegend(products: { sku_name: string; boxes: Box[] }[]): FrameLegendItem[] {
  return products
    .filter((p) => p.boxes.length > 0)
    .map((p, i) => ({ name: p.sku_name, count: p.boxes.length, color: FRAME_COLORS[i % FRAME_COLORS.length], boxes: p.boxes }));
}
