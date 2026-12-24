// What Category lists, finds and says about one product.
import type { ApiProduct } from "./api-types";
import { categoryOf } from "./category-ui.ts";
import type { NotInView, StockStatus } from "./shelf-now";
import { timeText } from "./time.ts";

export type Line = { label: string; items: ApiProduct[]; units: number | null };

/** "Slide · Potato Crisps": the heading a product stands under. */
function lineLabel(p: ApiProduct): string {
  const line = p.subcategory || (p.category ? categoryOf(p.category) : "");
  return [p.brand, line].filter(Boolean).join(" · ") || "Other";
}

/**
 * The total of a line: only what the shelf plan lists and the camera has in view can be added up,
 * and a total under one product would only repeat its number.
 */
function lineUnits(items: ApiProduct[]): number | null {
  const planned = items.filter((p) => p.in_shelf_plan !== false);
  const seen = planned.filter((p) => p.stock_status !== "NOT_IN_VIEW");
  if (planned.length < 2 || seen.length === 0) return null;
  return seen.reduce((sum, p) => sum + p.unit_count, 0);
}

export function linesOf(items: ApiProduct[]): Line[] {
  const lines = new Map<string, ApiProduct[]>();
  for (const p of items) lines.set(lineLabel(p), [...(lines.get(lineLabel(p)) ?? []), p]);
  return [...lines]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([label, of]) => ({ label, items: [...of].sort((a, b) => a.sku_name.localeCompare(b.sku_name)), units: lineUnits(of) }));
}

/** The store's list, and the rest of the catalogue. A store without a plan has no rest. */
export function splitList(items: ApiProduct[]): { list: ApiProduct[]; rest: ApiProduct[] } {
  const planned = items.some((p) => p.in_shelf_plan === true);
  const listed = (p: ApiProduct) => !planned || p.in_shelf_plan === true || (p.unit_count > 0 && p.is_flagged !== true);
  return { list: items.filter(listed), rest: items.filter((p) => !listed(p)) };
}

/** Lower case without Vietnamese marks, so "sua" finds "Sữa". */
function plain(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/đ/g, "d");
}

/** Codes are the team's: a viewer neither sees nor searches them. */
export function matches(p: ApiProduct, query: string, team: boolean): boolean {
  const fields = [p.sku_name, p.sku_name_en, p.category, p.subcategory, p.brand, p.manufacturer];
  if (team) fields.push(p.model_alias ?? null, p.barcode);
  const text = plain(fields.filter(Boolean).join(" "));
  return plain(query)
    .split(/\s+/)
    .every((word) => text.includes(word));
}

export function findProduct(items: ApiProduct[], name: string): ApiProduct | null {
  return items.find((p) => p.sku_id === name) ?? items.find((p) => p.sku_name === name) ?? null;
}

type About = { category?: string | null; subcategory?: string | null; pack_type?: string | null; pack_size?: string | null; manufacturer?: string | null };

/** "Snacks / Potato Crisps · Can, 150 g · Kinh Do" */
export function aboutText(info: About): string {
  return [
    [info.category, info.subcategory].filter(Boolean).join(" / "),
    [info.pack_type, info.pack_size].filter(Boolean).join(", "),
    info.manufacturer,
  ]
    .filter(Boolean)
    .join(" · ");
}

export type PhotoFacts = {
  units: number; // the number on the card
  status: StockStatus | null;
  notInView: Pick<NotInView, "since"> | null;
  numbered: boolean; // the card shows its number
  shown: number; // the outlines in this photo
  takenAt: string | null;
};

/** Why the photo and the number on the card do not say the same, or null when they do. */
export function photoNote({ units, status, notInView, numbered, shown, takenAt }: PhotoFacts, now: Date): string | null {
  const lastSeen = takenAt && shown > 0 ? `Last seen in this photo, ${timeText(takenAt, now)}.` : null;
  if (status === "NOT_IN_VIEW") {
    const since = notInView ? `Not in view since ${timeText(notInView.since, now)}.` : "Not in view.";
    return [since, lastSeen].filter(Boolean).join(" ");
  }
  if (units === 0) return lastSeen;
  return !numbered || shown === units ? null : `This photo shows ${shown}. The number above is the middle of the last three photos.`;
}

type Detail = { cv_output: { reading_id?: string | null } };

/**
 * The detail the card takes from a fresh read. While the team corrects a reading, only that same reading may take its
 * place (for its new photo link); a newer one waits until the form is closed.
 */
export function heldDetail<T extends Detail>(held: T | null, fresh: T, correcting: boolean): T {
  return correcting && held && held.cv_output.reading_id !== fresh.cv_output.reading_id ? held : fresh;
}

type Address = Pick<History, "state" | "pushState" | "replaceState" | "back">;

/** Opens a window of the list under its own address; `here` is the address now (path and query). */
export function openWindow(history: Address, here: string, url: string): void {
  if (here !== url) history.pushState({ fromList: true }, "", url);
}

/**
 * Closes it. One the page opened is left by going back, so the browser's Back does not open it again; one reached from
 * a link or a typed address gives its place to the page under it. Without a query there is no window left to close.
 */
export function closeWindow(history: Address, here: string): void {
  if (!here.includes("?")) return;
  if ((history.state as { fromList?: boolean } | null)?.fromList) history.back();
  else history.replaceState(null, "", here.slice(0, here.indexOf("?")));
}
