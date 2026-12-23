// Unit tests for the Model page's formats and table rows (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelSummary, ApiStat } from "./api-types";
import {
  ciText,
  dayRows,
  keptText,
  kpiCiText,
  kpiDisplay,
  KPI_ORDER,
  kpiRows,
  missedNoFlavourText,
  refusedText,
  noKeyLeftText,
  ourRows,
  periodRows,
  periodSkuRows,
  stoppedText,
} from "./model-ui.ts";

const NOW = new Date("2026-12-23T10:00:00+07:00");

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

const stat = (value: number | null, n: number, ci: [number, number] | null = null): ApiStat => ({ value, ci, n });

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

test("our measures: empty shelves, the 5-minute checks over the last 15 days, the display check and other goods", () => {
  const data = summary(20, 2, {
    presence: { agree: stat(0.9, 100), false_empty: stat(0.1, 30), missed_empty: stat(0, 40) },
    check_level: { frames: 12, count_mae: stat(1.3333, 30), count_bias: stat(-0.5, 30), presence_agree: stat(0.875, 40) },
    display_check: { agree: stat(null, 2), false_not_visible: 1, false_visible: 0 },
  });
  const got = byKey(ourRows(data, NOW));
  assert.equal(got.false_empty.value, "10.0%");
  assert.deepEqual([got.check_presence.value, got.check_presence.sample], ["87.5%", "40 SKU rows, last 15 days"]);
  assert.deepEqual([got.check_count_mae.value, got.check_count_mae.sample], ["1.33", "30 SKU rows, last 15 days"]);
  assert.deepEqual([got.display_check.value, got.display_check.sample], ["—", "2 of the 10 frames it needs"]);
  assert.deepEqual([got.out_of_scope_share.value, got.out_of_scope_share.target, got.out_of_scope_share.verdict], ["10.0%", "", ""]);
  assert.equal(got.out_of_scope_share.tone, "none");
  assert.match(got.out_of_scope_share.hint, /could not be judged/);
});

test("5-minute checks with nothing in the last 15 days say so", () => {
  const data = summary(20, 2, {
    check_level: { frames: 0, count_mae: stat(null, 0), count_bias: stat(null, 0), presence_agree: stat(null, 0) },
    out_of_scope_share: { value: null, n: 0 },
  });
  assert.deepEqual(
    ourRows(data, NOW).map((r) => [r.key, r.value, r.sample]),
    [
      ["check_presence", "—", "no labelled frame has a 5-minute check from the last 15 days"],
      ["check_count_mae", "—", "no labelled frame has a 5-minute check from the last 15 days"],
    ]
  );
});

test("a day has its frames and two numbers, a dash for one it cannot give", () => {
  assert.deepEqual(dayRows(summary(1, 1)), [{ day: "10 Dec", frames: 1, name: "too few", count: "—" }]);
  const full = summary(10, 1);
  full.by_day[0].audits = 10;
  assert.deepEqual(dayRows(full), [{ day: "10 Dec", frames: 10, name: "50.0%", count: "—" }]);
});

test("times of day: counts where there are few, a product only where it has enough somewhere", () => {
  const period = (frames: number, n: number, per_sku = {}) => ({
    frames,
    overall_identification_accuracy: stat(n ? 0.5 : null, n),
    presence_agree: stat(n ? 1 : null, n),
    per_sku,
  });
  const cell = { named_right: 0.9, found_right: 0.8, model_units: 30, true_units: 34, frames: 12, days: 3, enough: true };
  const periods = {
    morning: period(12, 40, { a: cell, b: { ...cell, enough: false } }),
    afternoon: period(2, 8, { a: { ...cell, enough: false } }),
    evening: period(0, 0),
  };
  assert.deepEqual(
    periodRows(periods).map((r) => [r.label, r.frames, r.name, r.shelf]),
    [["Morning", 12, "50.0%", "100.0%"], ["Afternoon", 2, "4 of 8", "8 of 8"], ["Evening", 0, "—", "—"]]
  );
  assert.deepEqual(periodSkuRows(periods), [{ sku: "a", found: ["80.0%", "—", "—"] }]);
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

test("the Model page says how much was kept from earlier answers", () => {
  assert.equal(keptText({ answers: 40, kept: 12 }), "12 of 40 answers were kept from an earlier answer the same day.");
  assert.equal(keptText({ answers: 1, kept: 1 }), "1 of 1 answer was kept from an earlier answer the same day.");
  assert.equal(keptText({ answers: 2, kept: 1 }), "1 of 2 answers were kept from an earlier answer the same day.");
  assert.equal(keptText({ answers: 40, kept: 0 }), null);
  assert.equal(keptText(undefined), null);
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

test("the 5-minute checks are judged on the frames that had a check, not on all the labelled frames", () => {
  const data = summary(20, 2, {
    check_level: { frames: 4, count_mae: stat(0.5, 30, [0.2, 0.8]), count_bias: stat(0, 30), presence_agree: stat(0.9, 20, [0.8, 1]) },
  });
  const got = byKey(ourRows(data, NOW));
  assert.deepEqual([got.check_presence.value, got.check_presence.ci, got.check_presence.verdict], ["18 of 20", "", "too few"]);
  assert.deepEqual([got.check_count_mae.value, got.check_count_mae.ci, got.check_count_mae.verdict], ["0.50", "", "too few"]);
});

test("processing time is counted per photo", () => {
  assert.equal(KPI_ORDER.find((k) => k.name === "avg_processing_time_ms")?.hint, "Model time per photo");
});

test("a check of an empty shelf on both sides has no unit to be off by, and says that", () => {
  const data = summary(20, 2, {
    check_level: { frames: 12, count_mae: stat(null, 0), count_bias: stat(null, 0), presence_agree: stat(1, 192) },
  });
  const got = byKey(ourRows(data, NOW));
  assert.deepEqual([got.check_count_mae.value, got.check_count_mae.sample], ["—", "no units on either side, last 15 days"]);
});

test("the 5-minute checks count the days of the last 15, not every day of the filter", () => {
  const data = summary(20, 10, {
    check_level: { frames: 11, count_mae: stat(0.5, 118, [0.31, 0.72]), count_bias: stat(0, 118), presence_agree: stat(0.93, 180, [0.9, 0.96]) },
  });
  // ten days of labels, only the last of them inside the 15 days
  data.by_day = data.by_day.map((d, i) => ({ ...d, day: i === 9 ? "2026-12-22" : `2026-11-0${i + 1}` }));
  const got = byKey(ourRows(data, NOW));
  assert.deepEqual([got.check_presence.value, got.check_presence.ci, got.check_presence.verdict], ["167 of 180", "", "too few"]);
  assert.deepEqual([got.check_count_mae.ci, got.check_count_mae.verdict], ["", "too few"]);
});

test("a count of kept answers has its thousands marked", () => {
  assert.equal(keptText({ answers: 1413, kept: 1225 }), "1,225 of 1,413 answers were kept from an earlier answer the same day.");
});

test("missed units without a visible flavour are one sentence", () => {
  assert.equal(
    missedNoFlavourText([{ name: "Slide — flavour not visible", units: 154 }, { name: "Vinamilk — flavour not visible", units: 4 }]),
    "158 missed units had no visible flavour (154 Slide, 4 Vinamilk); the rows above leave them out."
  );
  assert.equal(missedNoFlavourText([{ name: "Slide — flavour not visible", units: 1 }]), "1 missed unit had no visible flavour (1 Slide); the rows above leave it out.");
  assert.equal(missedNoFlavourText([{ name: "Flavour not visible", units: 2 }]), "2 missed units had no visible flavour (2 of no known brand); the rows above leave them out.");
  assert.equal(missedNoFlavourText([]), null);
  assert.equal(missedNoFlavourText(undefined), null);
});

test("only the server's own reason is shown when something was refused", () => {
  const api = (status: number, code: string, message: string) => Object.assign(new Error(message), { name: "ApiError", status, code });
  assert.equal(refusedText(api(409, "REQUEST_PENDING", "Another request waits."), "Not saved. Try again."), "Another request waits.");
  assert.equal(refusedText(api(500, "HTTP_500", "Request failed (500)"), "Not saved. Try again."), "Not saved. Try again.");
  assert.equal(refusedText(api(401, "HTTP_401", "Unauthorized"), "Not saved. Try again."), "Not saved. Try again.");
  assert.equal(refusedText(new TypeError("Failed to fetch"), "Not saved. Try again."), "Not saved. Try again.");
});
