// The numbers at the top of the Model page: whether the labelled frames are enough to judge, the three headline
// numbers and what went wrong with each product.
import type { ApiModelSummary, ReliabilityBadge } from "./api-types";
import { count } from "./format.ts";

/** The sample rule of backend/audit_scoring.py (design 1.3). */
export const ENOUGH = { frames: 10, days: 2, units: 20 };

export function enoughSamples(s: { frames?: number; days?: number; true_units?: number }): boolean {
  return (s.frames ?? 0) >= ENOUGH.frames && (s.days ?? 0) >= ENOUGH.days && (s.true_units ?? 0) >= ENOUGH.units;
}

/** The sentence under "Accuracy": how much was labelled, and what it takes when that is too little. */
export function sampleText(frames: number, days: number, choice = "live"): string {
  if (frames === 0) {
    if (choice === "14") return "No labelled frame in the last 14 days.";
    return choice === "all" ? "No labelled frame yet." : "No labelled frame of this version yet.";
  }
  const has = `${count(frames, "labelled frame")} on ${count(days, "day")}`;
  if (frames >= ENOUGH.frames && days >= ENOUGH.days) return `${has}.`;
  return `${has}: too few to judge, it takes ${ENOUGH.frames} frames on ${ENOUGH.days} days.`;
}

export type Tone = "met" | "missed" | "none";

export interface Headline {
  key: "name" | "count" | "seen";
  title: string;
  value: string;
  detail: string;
  tone: Tone;
}

const share = (value: number): string => `${(value * 100).toFixed(1)}%`;

/** "95% interval 77–99%", or "" without one and when both ends read the same: that says nothing. */
function intervalText(ci: [number, number] | null | undefined): string {
  if (!ci) return "";
  const [lo, hi] = ci.map((end) => Math.round(end * 100));
  return lo === hi ? "" : `95% interval ${lo}–${hi}%`;
}

/** One of the three: a count until its frames, days and denominator are enough, then a percent with its detail. */
function headline(
  key: Headline["key"],
  title: string,
  sample: { frames: number; days: number },
  part: { right: number; of: number } | null,
  one: string,
  judged: { detail: string; tone: Tone }
): Headline {
  if (!part || part.of === 0) return { key, title, value: "—", detail: "", tone: "none" };
  if (!enoughSamples({ ...sample, true_units: part.of })) {
    const many = one === "box" ? "boxes" : `${one}s`;
    return { key, title, value: `${part.right.toLocaleString("en-US")} of ${count(part.of, one, many)}`, detail: "", tone: "none" };
  }
  return { key, title, value: share(part.right / part.of), ...judged };
}

const toneOf = (met: boolean | null | undefined): Tone => (met === true ? "met" : met === false ? "missed" : "none");

/** How many of the products really on the shelf the model said were there. A product that is absent for both sides
 * is not counted: with 48 of 52 rows like that, agreeing on them would hide every miss. */
function seenThere(presence: ApiModelSummary["presence"]): { right: number; of: number } | null {
  if (!presence) return null; // an older backend
  const there = presence.agree.n - presence.missed_empty.n;
  const calledEmpty = Math.round((presence.false_empty.value ?? 0) * presence.false_empty.n);
  return { right: there - calledEmpty, of: there };
}

export function headlines(summary: ApiModelSummary): Headline[] {
  const sample = { frames: summary.n_audits, days: summary.by_day.length };
  const named = summary.kpis.sku_identification_accuracy;
  const counted = summary.kpis.minor_error_rate; // judged and met on exact + minor, not on the minor share
  const part = (value: number | null | undefined, n: number) =>
    value === null || value === undefined ? null : { right: Math.round(value * n), of: n };
  const seen = seenThere(summary.presence);
  const target = (t: [string, number] | undefined) => (t ? `target ${Math.round(t[1] * 100)}%` : "");

  return [
    headline("name", "Right name", sample, named ? part(named.value, named.n) : null, "box", {
      detail: [intervalText(named?.ci), target(named?.target)].filter(Boolean).join(" · "),
      tone: toneOf(named?.met),
    }),
    headline("count", "Right count, within 2", sample, counted ? part(counted.exact_or_minor, counted.n) : null, "count", {
      detail: counted ? `exact + minor, ${target(counted.target)}` : "",
      tone: toneOf(counted?.met),
    }),
    // Datagent sets no target for this one, so it is never green or red
    headline("seen", "Seen when it is there", sample, seen, "product", {
      detail: seen ? `${seen.right.toLocaleString("en-US")} of ${count(seen.of, "product")}` : "",
      tone: "none",
    }),
  ];
}

// labels of the confusion table that are not products (backend/audit_scoring.py)
const MISSED = "MISSED";
const UNRECOGNIZED = "UNRECOGNIZED";
const NOT_PRODUCTS = new Set(["NOT_PRODUCT", "OTHER_GOODS"]);

interface Mistake {
  sku: string;
  rank: number;
  units: number;
  text: string;
}

/** The name of the product read, without the words it starts with in common with the one really there ("Slide"),
 * unless only a size would be left. */
function shortName(said: string, truth: string): string {
  if (said === truth) return said; // nothing would tell the two apart
  const words = said.split(" ");
  const other = truth.split(" ");
  let same = 0;
  while (same < words.length - 1 && words[same] === other[same]) same += 1;
  while (same > 0 && /^\d/.test(words[same])) same -= 1;
  return words.slice(same).join(" ");
}

/** What the confusion table says went wrong, one entry per product and kind: on the product really there, or, for a
 * box on something that is none of ours, on the product the model saw in it. The most units come first. */
function mistakes(summary: ApiModelSummary): Mistake[] {
  const names = summary.sku_names ?? {};
  const found: Mistake[] = [];
  for (const [cell, units] of Object.entries(summary.confusion.cells)) {
    const [said, truth] = cell.split("|");
    if (said === truth || units === 0) continue;
    if (NOT_PRODUCTS.has(truth)) {
      if (said !== UNRECOGNIZED) found.push({ sku: said, rank: 3, units, text: `${count(units, "box", "boxes")} on other goods` });
    } else if (said === MISSED) {
      found.push({ sku: truth, rank: 1, units, text: `${units} not seen` });
    } else if (said === UNRECOGNIZED) {
      found.push({ sku: truth, rank: 2, units, text: `${units} given no name` });
    } else {
      found.push({ sku: truth, rank: 0, units, text: `${units} read as ${shortName(names[said] ?? said, names[truth] ?? truth)}` });
    }
  }
  return found.sort((a, b) => a.sku.localeCompare(b.sku) || b.units - a.units || a.rank - b.rank);
}

export interface ProductRow {
  sku: string;
  name: string;
  named: string;
  found: string;
  wrong: string[];
  badge?: ReliabilityBadge;
}

/** Each product both ways, the ones with most mistakes first and then the ones with most units. A product is judged
 * on its own samples, so it stays a count while the whole set is already a percent. */
export function productRows(summary: ApiModelSummary): ProductRow[] {
  const all = mistakes(summary);
  const listed = new Set(summary.per_sku.map((r) => r.sku_id));
  // a mistake can be on a product the API sends no row for; it still has to show
  const unlisted = [...new Set(all.map((m) => m.sku))]
    .filter((sku) => !listed.has(sku))
    .map((sku_id) => ({ sku_id, model_units: 0, true_units: 0, id_accuracy: null, found_right: null, badge: undefined }));
  return [...summary.per_sku, ...unlisted]
    .map((r) => {
      const mine = all.filter((m) => m.sku === r.sku_id);
      const isEnough = enoughSamples(r);
      const both = (value: number | null | undefined, of: number) => {
        if (value === null || value === undefined || of === 0) return "—";
        return isEnough ? share(value) : `${Math.round(value * of)} of ${of}`;
      };
      return {
        units: r.true_units,
        lost: mine.reduce((sum, m) => sum + m.units, 0),
        row: {
          sku: r.sku_id,
          name: summary.sku_names?.[r.sku_id] ?? r.sku_id,
          named: both(r.id_accuracy, r.model_units),
          found: both(r.found_right, r.true_units),
          wrong: mine.map((m) => m.text),
          badge: r.badge,
        },
      };
    })
    .sort((a, b) => b.lost - a.lost || b.units - a.units || a.row.name.localeCompare(b.row.name))
    .map((p) => p.row);
}

/** Whether no product on show has a rating: the list then says so once instead of on every row. */
export function noneRated(rows: { badge?: ReliabilityBadge }[]): boolean {
  const rated = rows.filter((r) => r.badge);
  return rated.length > 0 && rated.every((r) => r.badge === "insufficient");
}

export interface SummaryQuery {
  choice: string;
  days: number;
  version?: string;
}

/** What GET /model/summary is asked for under a choice of "Frames from". live: the live version's id, undefined while
 * the versions are not read, null when there is none to be had; then "Live version" becomes "Last 14 days". */
export function summaryQuery(choice: string, live: string | null | undefined): SummaryQuery | null {
  if (choice === "live") {
    if (live === undefined) return null;
    return live === null ? { choice: "14", days: 14 } : { choice, days: 0, version: live };
  }
  if (choice === "14") return { choice, days: 14 };
  if (choice === "all") return { choice, days: 0 };
  return { choice, days: 0, version: choice };
}

/** The menu. seen: every version a summary has named as having labelled frames. */
export function menuOptions(live: string | null | undefined, seen: string[]): { value: string; label: string }[] {
  return [
    ...(live === null ? [] : [{ value: "live", label: "Live version" }]),
    { value: "14", label: "Last 14 days" },
    { value: "all", label: "All time" },
    ...seen
      .filter((v) => v !== live)
      .map((v) => ({ value: v, label: v === "unknown" ? "Before versions were recorded" : v })),
  ];
}
