/**
 * Labels, number formats and table rows of the Model page. The 12 KPIs and their pilot targets are Datagent's
 * ("Validation - Accuracy Report", part B); values come from GET /model/summary. Intervals are 95%, from resampling
 * whole labelled frames (docs/superpowers/specs/2026-11-24-reliability-design.md, 1.2c).
 */

import type { ApiInterval, ApiModelSummary, ApiStat, DayPeriod } from "./api-types";
import { ENOUGH, enoughSamples } from "./accuracy.ts";
import { count } from "./format.ts";
import { dayText, ictDay } from "./time.ts";

export interface KpiValue {
  value: number | null;
  target: [string, number];
  met: boolean | null;
  n: number;
}

export const KPI_ORDER: { name: string; label: string; hint: string }[] = [
  { name: "sku_identification_accuracy", label: "SKU identification (top 50)", hint: "Boxes named with the right SKU, top 50 SKUs by volume" },
  { name: "overall_identification_accuracy", label: "Identification, all SKUs", hint: "Boxes named with the right SKU" },
  { name: "unit_count_mae", label: "Count error (MAE)", hint: "Mean units off per SKU per frame" },
  { name: "unit_count_accuracy_avg", label: "Count accuracy", hint: "Average closeness of the count to the truth" },
  { name: "exact_match_rate", label: "Exact match", hint: "SKU rows counted exactly and named right" },
  { name: "minor_error_rate", label: "Minor error (1–2)", hint: "SKU rows off by 1–2 units; target is exact + minor" },
  { name: "missed_sku_rate", label: "Missed SKU", hint: "SKUs on the shelf the model did not report" },
  { name: "false_detection_rate", label: "False detection", hint: "Boxes on something that is not one of our SKUs" },
  { name: "avg_confidence_correct", label: "Confidence when right", hint: "Average score of boxes named right" },
  { name: "avg_confidence_incorrect", label: "Confidence when wrong", hint: "Average score of wrong boxes (the model should doubt them)" },
  { name: "avg_processing_time_ms", label: "Processing time", hint: "Model time per photo" },
  { name: "unrecognized_product_rate", label: "Unrecognized", hint: "Boxes the model could not name" },
];

const PERCENT = new Set([
  "sku_identification_accuracy",
  "overall_identification_accuracy",
  "unit_count_accuracy_avg",
  "exact_match_rate",
  "minor_error_rate",
  "missed_sku_rate",
  "false_detection_rate",
  "unrecognized_product_rate",
]);

const OPS: Record<string, string> = { ">=": "≥", "<=": "≤", ">": ">", "<": "<" };

export type Tone = "met" | "missed" | "none";

/** One KPI as text: "—" when there are no samples (never 0), its target, and whether it meets the target. */
export function kpiDisplay(name: string, kpi: KpiValue): { text: string; targetText: string; tone: Tone } {
  const [op, threshold] = kpi.target;
  let value: (v: number) => string;
  let target: (v: number) => string;
  if (PERCENT.has(name)) {
    value = (v) => `${(v * 100).toFixed(1)}%`;
    target = (v) => `${Math.round(v * 100)}%`;
  } else if (name === "avg_processing_time_ms") {
    value = (v) => `${Math.round(v)} ms`;
    target = (v) => `${v.toLocaleString("en-US")} ms`;
  } else {
    value = (v) => v.toFixed(2);
    target = (v) => `${v}`;
  }
  return {
    text: kpi.value === null ? "—" : value(kpi.value),
    targetText: `${OPS[op] ?? op} ${target(threshold)}`,
    tone: kpi.met === null ? "none" : kpi.met ? "met" : "missed",
  };
}

/** A share 0..1 as "12.5%", or "—". */
export function pct(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${(value * 100).toFixed(1)}%`;
}

/** A 95% interval: "(75–83%)" for shares, "(0.50–0.83)" for counts and scores; "" without one (under 2 frames) and
 * when both ends read the same, which says nothing. */
export function ciText(ci: ApiInterval | undefined, unit: "percent" | "number" = "percent"): string {
  if (!ci) return "";
  const [lo, hi] = ci.map((end) => (unit === "percent" ? String(Math.round(end * 100)) : end.toFixed(2)));
  if (lo === hi) return "";
  return unit === "percent" ? `(${lo}–${hi}%)` : `(${lo}–${hi})`;
}

/** The interval of a KPI, in the KPI's unit; "" when it has none (processing time, under 2 frames). */
export function kpiCiText(name: string, ci: ApiInterval | undefined): string {
  return ciText(ci, PERCENT.has(name) ? "percent" : "number");
}

export const PERIODS: { key: DayPeriod; label: string; hours: string }[] = [
  { key: "morning", label: "Morning", hours: "before 12:00" },
  { key: "afternoon", label: "Afternoon", hours: "12:00–17:00" },
  { key: "evening", label: "Evening", hours: "from 17:00" },
];

export const PERIOD_NOTE =
  "Hours in UTC+7. Errors change with the light and with how the display is packed, so each time of day is scored " +
  "on its own.";

export const PRODUCT_NOTE =
  "Named right: of the boxes given this name. Found right: of its units really there.";

export interface KpiRow {
  key: string;
  label: string;
  hint: string;
  value: string;
  ci: string;
  target: string;
  sample: string;
  verdict: "met" | "not met" | "too few" | "";
  tone: Tone;
}

/** Above this share of boxes that could not be judged, the page says so above the products. */
export const OUT_OF_SCOPE_LIMIT = 0.05;

// what the n of each KPI counts
const COUNTED: Record<string, [string, string?]> = {
  sku_identification_accuracy: ["box", "boxes"],
  overall_identification_accuracy: ["box", "boxes"],
  unit_count_mae: ["SKU row"],
  unit_count_accuracy_avg: ["SKU row"],
  exact_match_rate: ["SKU row"],
  minor_error_rate: ["SKU row"],
  missed_sku_rate: ["SKU row"],
  false_detection_rate: ["box", "boxes"],
  avg_confidence_correct: ["box", "boxes"],
  avg_confidence_incorrect: ["box", "boxes"],
  avg_processing_time_ms: ["photo"],
  unrecognized_product_rate: ["box", "boxes"],
};

type Sample = { frames: number; days: number };
const sampleOf = (s: ApiModelSummary): Sample => ({ frames: s.n_audits, days: s.by_day.length });

const enough = (sample: Sample, n: number) => enoughSamples({ ...sample, true_units: n });

/** A share of n: a percent once the samples are enough, before that the count itself, "7 of 9". */
function shareText(value: number | null, n: number, isEnough: boolean): string {
  if (value === null) return "—";
  return isEnough ? pct(value) : `${Math.round(value * n)} of ${n}`;
}

/** Met, missed or too few: a verdict is given only on enough samples. */
function judge(isEnough: boolean, met: boolean | null | undefined): Pick<KpiRow, "verdict" | "tone"> {
  if (!isEnough) return { verdict: "too few", tone: "none" };
  if (met === null || met === undefined) return { verdict: "", tone: "none" };
  return met ? { verdict: "met", tone: "met" } : { verdict: "not met", tone: "missed" };
}

/** Datagent's 12 KPIs in their order. "Minor error" has no target of its own: the 75% is for exact and minor
 * together, which gets the row after it. */
export function kpiRows(summary: ApiModelSummary): KpiRow[] {
  const sample = sampleOf(summary);
  return KPI_ORDER.flatMap(({ name, label, hint }) => {
    const kpi = summary.kpis[name];
    if (!kpi) return [];
    // processing time is measured on every photo counted and needs no labels
    const isEnough = name === "avg_processing_time_ms" ? kpi.n > 0 : enough(sample, kpi.n);
    const [one, many] = COUNTED[name];
    const shown = kpiDisplay(name, kpi);
    // count accuracy is an average closeness, not a share of rows: "x of n" would be a count nobody made
    const value =
      name === "unit_count_accuracy_avg"
        ? isEnough ? shown.text : "—"
        : PERCENT.has(name) ? shareText(kpi.value, kpi.n, isEnough) : shown.text;
    const row: KpiRow = {
      key: name,
      label,
      hint,
      value,
      ci: isEnough ? kpiCiText(name, kpi.ci) : "",
      target: shown.targetText,
      sample: count(kpi.n, one, many),
      ...judge(isEnough, kpi.met),
    };
    if (name !== "minor_error_rate") return [row];
    const both = kpi.exact_or_minor ?? null;
    return [
      { ...row, target: "", ...judge(isEnough, null) },
      {
        ...row,
        key: "exact_or_minor",
        label: "Exact + minor",
        hint: "SKU rows counted exactly or off by 1–2 units",
        value: shareText(both, kpi.n, isEnough),
        ci: "",
      },
    ];
  });
}

/** A row of a share that Datagent does not list and nobody has set a target for. */
function statRow(key: string, label: string, hint: string, stat: ApiStat, sample: Sample, after = ""): KpiRow {
  const isEnough = enough(sample, stat.n);
  return {
    key,
    label,
    hint,
    value: shareText(stat.value, stat.n, isEnough),
    ci: isEnough ? ciText(stat.ci) : "",
    target: "",
    sample: `${count(stat.n, "SKU row")}${after}`,
    ...judge(isEnough, null),
  };
}

const NO_CHECKS = "no labelled frame has a 5-minute check from the last 15 days";
const NO_UNITS = "no units on either side, last 15 days";
const CHECK_DAYS = 15; // how long a 5-minute check is kept

/** Our own measures under Datagent's: empty shelves, the 5-minute checks, the display check and the boxes nobody
 * could judge. A measure an older backend does not send has no row. */
export function ourRows(summary: ApiModelSummary, now: Date = new Date()): KpiRow[] {
  const sample = sampleOf(summary);
  const rows: KpiRow[] = [];
  const { presence, check_level: checks, display_check: display, out_of_scope_share: outside } = summary;

  if (presence) {
    rows.push(
      statRow("false_empty", "False empty", "Of the rows the model called empty, those where units were there", presence.false_empty, sample),
      statRow("missed_empty", "Missed empty", "Of the rows really empty, those where the model still counted units", presence.missed_empty, sample)
    );
  }
  if (checks) {
    // only the frames that still have their check count, not every labelled frame of the filter
    // the API sends no days for them: the labelled days young enough to still have a check
    const since = ictDay(new Date(now.getTime() - CHECK_DAYS * 86_400_000));
    const checked = { frames: checks.frames, days: summary.by_day.filter((d) => d.day >= since).length };
    const agree = checks.presence_agree;
    const off = checks.count_mae;
    const last = ", last 15 days";
    const why = checks.frames === 0 ? NO_CHECKS : NO_UNITS;
    const none = { value: "—", ci: "", sample: why, verdict: "" as const, tone: "none" as const };
    const same = statRow("check_presence", "5-minute checks: same answer on the shelf or not", "The numbers Home uses, against the labelled frames", agree, checked, last);
    rows.push(agree.value === null ? { ...same, ...none } : same);
    const units: KpiRow = {
      key: "check_count_mae",
      label: "5-minute checks: units off per product",
      hint: "Mean units between the 5-minute check and the labelled frame",
      value: off.value === null ? "—" : off.value.toFixed(2),
      ci: enough(checked, off.n) ? ciText(off.ci, "number") : "",
      target: "",
      sample: `${count(off.n, "SKU row")}${last}`,
      ...judge(enough(checked, off.n), null),
    };
    rows.push(off.value === null ? { ...units, ...none } : units);
  }
  if (display) {
    const { value, n, ci } = display.agree;
    const known = value !== null;
    rows.push({
      key: "display_check",
      label: "Display in view, same as the labellers",
      hint: known
        ? `Wrongly "not in view" ${display.false_not_visible} · wrongly "in view" ${display.false_visible}`
        : "Whether the camera still sees the display, as the labellers saw it",
      value: known ? pct(value) : "—",
      ci: known ? ciText(ci) : "",
      target: "",
      sample: known ? count(n, "frame") : `${n} of the 10 frames it needs`,
      verdict: known ? "" : "too few",
      tone: "none",
    });
  }
  if (outside.value !== null) {
    const isEnough = enough(sample, outside.n);
    rows.push({
      key: "out_of_scope_share",
      label: "Out of scope boxes",
      hint: "Boxes that could not be judged (almost hidden, lower tier, flavour unclear), left out of every number",
      value: shareText(outside.value, outside.n, isEnough),
      ci: "",
      target: "",
      sample: count(outside.n, "box", "boxes"),
      ...judge(isEnough, null),
    });
  }
  return rows;
}

/** One row per labelled day, never with a verdict. A day under the frames a judgement takes says "too few" instead of
 * a percent; the API sends no denominators per day, so its frames alone say it. */
export function dayRows(summary: ApiModelSummary): { day: string; frames: number; name: string; count: string }[] {
  return summary.by_day.map((d) => {
    const text = (value: number | null) => (value !== null && d.audits < ENOUGH.frames ? "too few" : pct(value));
    return {
      day: dayText(d.day),
      frames: d.audits,
      name: text(d.overall_identification_accuracy),
      count: text(d.exact_or_minor_rate),
    };
  });
}

export interface PeriodRow {
  key: DayPeriod;
  label: string;
  hours: string;
  frames: number;
  name: string;
  shelf: string;
}

/** Right name and on-the-shelf-or-not at each time of day; no days are sent per part of day, so the frames and the
 * denominator alone say whether there are enough. */
export function periodRows(periods: NonNullable<ApiModelSummary["by_period"]>): PeriodRow[] {
  return PERIODS.map(({ key, label, hours }) => {
    const p = periods[key];
    const text = (s: ApiStat) => shareText(s.value, s.n, enough({ frames: p.frames, days: 2 }, s.n));
    return {
      key,
      label,
      hours,
      frames: p.frames,
      name: text(p.overall_identification_accuracy),
      shelf: text(p.presence_agree),
    };
  });
}

/** Found right of one product at each time of day: only products with enough samples in some part of the day. */
export function periodSkuRows(periods: NonNullable<ApiModelSummary["by_period"]>): { sku: string; found: string[] }[] {
  const skus = new Set(PERIODS.flatMap(({ key }) => Object.entries(periods[key].per_sku)
    .filter(([, cell]) => cell.enough)
    .map(([sku]) => sku)));
  return [...skus].sort().map((sku) => ({
    sku,
    found: PERIODS.map(({ key }) => {
      const cell = periods[key].per_sku[sku];
      return cell?.enough ? pct(cell.found_right) : "—";
    }),
  }));
}

/** How much of the labelled frames' answers were kept from an earlier answer the same day; null when none was. */
export function keptText(kept: { answers: number; kept: number } | undefined): string | null {
  if (!kept || kept.kept === 0) return null;
  return `${kept.kept.toLocaleString("en-US")} of ${count(kept.answers, "answer was", "answers were")} kept from an earlier answer the same day.`;
}

/** For team admins: the closed title of "Labeller agreement" and, inside, whose checks have stopped because no
 * answer key is left for them; null when nobody's have. */
export function stoppedText(without: string[]): string | null {
  if (without.length === 0) return null;
  return `checks stopped for ${count(without.length, "labeller")}`;
}

export function noKeyLeftText(without: string[]): string | null {
  if (without.length === 0) return null;
  return (
    `No answer key is left for ${without.join(", ")}, so their checks have stopped. ` +
    "A new key helps only on a frame that someone else labelled and someone else marked."
  );
}

/** Missed cans whose flavour was not visible, by look-alike group, in one sentence; null without any. */
export function missedNoFlavourText(entries: { name: string; units: number }[] | undefined): string | null {
  const total = (entries ?? []).reduce((sum, e) => sum + e.units, 0);
  if (total === 0) return null;
  // The API names a group "Slide — flavour not visible", or only "Flavour not visible" when no product of it has a brand.
  const brand = (name: string) => name.replace(/(^| — )flavour not visible$/i, "") || "of no known brand";
  const parts = entries!.map((e) => `${e.units.toLocaleString("en-US")} ${brand(e.name)}`).join(", ");
  return `${count(total, "missed unit")} had no visible flavour (${parts}); the rows above leave ${total === 1 ? "it" : "them"} out.`;
}

/** What to say when a request or a save was refused: the server's own reason, else `fallback`. A browser's words
 * ("Failed to fetch") or a bare HTTP number help nobody. */
export function refusedText(err: unknown, fallback: string): string {
  const e = err as { name?: string; status?: number; code?: string; message?: string } | null;
  const own = e?.name === "ApiError" && (e.status ?? 500) < 500 && !e.code?.startsWith("HTTP_");
  return own && e.message ? e.message : fallback;
}
