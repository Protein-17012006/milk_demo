/**
 * The 12 KPI rows of the Model page's download, and the words of the team admins' block on Label. The 12 KPIs and their pilot targets are Datagent's
 * ("Validation - Accuracy Report", part B); values come from GET /model/summary. Intervals are 95%, from resampling
 * whole labelled frames (docs/superpowers/specs/2026-11-24-reliability-design.md, 1.2c).
 */

import type { ApiInterval, ApiModelSummary } from "./api-types";
import { enoughSamples } from "./accuracy.ts";
import { count } from "./format.ts";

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

/** What to say when a request or a save was refused: the server's own reason, else `fallback`. A browser's words
 * ("Failed to fetch") or a bare HTTP number help nobody. */
export function refusedText(err: unknown, fallback: string): string {
  const e = err as { name?: string; status?: number; code?: string; message?: string } | null;
  const own = e?.name === "ApiError" && (e.status ?? 500) < 500 && !e.code?.startsWith("HTTP_");
  return own && e.message ? e.message : fallback;
}
