// Unit tests for the Model page's formats and table rows (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelSummary } from "./api-types";
import {
  ciText,
  kpiCiText,
  kpiDisplay,
  KPI_ORDER,
  kpiRows,
  refusedText,
  noKeyLeftText,
  stoppedText,
} from "./model-ui.ts";

test("a share is shown as a percentage beside its target", () => {
  assert.deepEqual(
    kpiDisplay("overall_identification_accuracy", { value: 0.5, target: [">=", 0.6], met: false, n: 4 }),
    { text: "50.0%", targetText: "≥ 60%", tone: "missed" }
  );
});

test("a KPI without samples shows a dash, never zero", () => {
  assert.deepEqual(
    kpiDisplay("unit_count_mae", { value: null, target: ["<=", 2], met: null, n: 0 }),
    { text: "—", targetText: "≤ 2", tone: "none" }
  );
});

test("counts, confidences and times keep their own units", () => {
  assert.equal(kpiDisplay("unit_count_mae", { value: 0.6667, target: ["<=", 2], met: true, n: 3 }).text, "0.67");
  assert.equal(kpiDisplay("avg_confidence_incorrect", { value: 0.8867, target: ["<", 0.5], met: false, n: 3 }).text, "0.89");
  assert.deepEqual(
    kpiDisplay("avg_processing_time_ms", { value: 54.4, target: ["<=", 30000], met: true, n: 900 }),
    { text: "54 ms", targetText: "≤ 30,000 ms", tone: "met" }
  );
});

test("a 95% interval is shown in the unit of its number, and not at all without one or when its ends read the same", () => {
  assert.equal(ciText([0.75, 0.83]), "(75–83%)");
  assert.equal(ciText([0.5, 0.8333], "number"), "(0.50–0.83)");
  assert.equal(ciText([1, 1]), "");
  assert.equal(ciText(null), "");
  assert.equal(ciText(undefined), "");
});

test("a KPI's interval follows the KPI's unit", () => {
  assert.equal(kpiCiText("overall_identification_accuracy", [0.5, 0.625]), "(50–63%)");
  assert.equal(kpiCiText("unit_count_mae", [0.6667, 2]), "(0.67–2.00)");
  assert.equal(kpiCiText("avg_processing_time_ms", undefined), "");
});

function summary(frames: number, days: number, over: Partial<ApiModelSummary> = {}): ApiModelSummary {
  const kpi = (value: number | null, target: [string, number], n: number, met: boolean | null = true) => ({ value, target, met, n });
  return {
    n_audits: frames,
    by_day: Array.from({ length: days }, (_, i) => ({
      day: `2026-12-${10 + i}`,
      audits: 1,
      overall_identification_accuracy: 0.5,
      unit_count_mae: 1,
      exact_or_minor_rate: null,
    })),
    kpis: {
      sku_identification_accuracy: { ...kpi(0.9, [">=", 0.8], 40), ci: [0.8, 0.95] },
      unit_count_mae: kpi(0.5, ["<=", 2], 30),
      minor_error_rate: { ...kpi(0.1, [">=", 0.75], 40), exact_or_minor: 0.9 },
    },
    out_of_scope_share: { value: 0.1, n: 30 },
    ...over,
  } as ApiModelSummary;
}

const byKey = (rows: { key: string }[]) => Object.fromEntries(rows.map((r) => [r.key, r])) as Record<string, Record<string, string>>;

test("the KPI rows keep Datagent's order, with the 75% target on exact and minor together", () => {
  const rows = kpiRows(summary(20, 2));
  assert.deepEqual(rows.map((r) => r.key), ["sku_identification_accuracy", "unit_count_mae", "minor_error_rate", "exact_or_minor"]);
  const got = byKey(rows);
  assert.deepEqual(
    [got.sku_identification_accuracy.value, got.sku_identification_accuracy.ci, got.sku_identification_accuracy.target, got.sku_identification_accuracy.sample, got.sku_identification_accuracy.verdict],
    ["90.0%", "(80–95%)", "≥ 80%", "40 boxes", "met"]
  );
  assert.deepEqual([got.minor_error_rate.value, got.minor_error_rate.target, got.minor_error_rate.verdict], ["10.0%", "", ""]);
  assert.deepEqual([got.exact_or_minor.value, got.exact_or_minor.target, got.exact_or_minor.verdict], ["90.0%", "≥ 75%", "met"]);
});

test("with few samples a KPI is a count, without interval or verdict", () => {
  const got = byKey(kpiRows(summary(2, 1)));
  assert.deepEqual(
    [got.sku_identification_accuracy.value, got.sku_identification_accuracy.ci, got.sku_identification_accuracy.verdict, got.sku_identification_accuracy.tone],
    ["36 of 40", "", "too few", "none"]
  );
  assert.deepEqual([got.unit_count_mae.value, got.unit_count_mae.verdict], ["0.50", "too few"]);
  assert.equal(got.exact_or_minor.value, "36 of 40");
});

test("the admin block says whose checks have stopped and what a new key takes", () => {
  assert.equal(stoppedText([]), null);
  assert.equal(noKeyLeftText([]), null);
  assert.equal(stoppedText(["a@example.com"]), "checks stopped for 1 labeller");
  assert.equal(
    noKeyLeftText(["a@example.com", "b@example.com"]),
    "No answer key is left for a@example.com, b@example.com, so their checks have stopped. " +
      "A new key helps only on a frame that someone else labelled and someone else marked."
  );
});

test("count accuracy is an average closeness, so with few samples it is never written as a count", () => {
  const data = summary(2, 1);
  data.kpis.unit_count_accuracy_avg = { value: 0.5, target: [">=", 0.75], met: false, n: 9 };
  const row = byKey(kpiRows(data)).unit_count_accuracy_avg;
  assert.deepEqual([row.value, row.sample, row.verdict], ["—", "9 SKU rows", "too few"]);
  data.n_audits = 20;
  data.by_day = summary(20, 2).by_day;
  data.kpis.unit_count_accuracy_avg.n = 30;
  assert.equal(byKey(kpiRows(data)).unit_count_accuracy_avg.value, "50.0%");
});

test("processing time needs no labels: only its own photos say whether it is judged", () => {
  const data = summary(2, 1);
  data.kpis.avg_processing_time_ms = { value: 210, target: ["<=", 30000], met: true, n: 4000 };
  const row = byKey(kpiRows(data)).avg_processing_time_ms;
  assert.deepEqual([row.value, row.sample, row.verdict, row.tone], ["210 ms", "4,000 photos", "met", "met"]);
});

test("processing time is counted per photo", () => {
  assert.equal(KPI_ORDER.find((k) => k.name === "avg_processing_time_ms")?.hint, "Model time per photo");
});

test("only the server's own reason is shown when something was refused", () => {
  const api = (status: number, code: string, message: string) => Object.assign(new Error(message), { name: "ApiError", status, code });
  assert.equal(refusedText(api(409, "REQUEST_PENDING", "Another request waits."), "Not saved. Try again."), "Another request waits.");
  assert.equal(refusedText(api(500, "HTTP_500", "Request failed (500)"), "Not saved. Try again."), "Not saved. Try again.");
  assert.equal(refusedText(api(401, "HTTP_401", "Unauthorized"), "Not saved. Try again."), "Not saved. Try again.");
  assert.equal(refusedText(new TypeError("Failed to fetch"), "Not saved. Try again."), "Not saved. Try again.");
});
