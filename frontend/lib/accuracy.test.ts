// The accuracy part of the Model page: what counts as enough samples, the three numbers and what went wrong.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelSummary, ApiStat } from "./api-types";
import { enoughSamples, headlines, sampleText, wentWrong } from "./accuracy.ts";

const stat = (value: number | null, n: number): ApiStat => ({ value, ci: null, n });

/** A summary with just what these functions read; `frames` labelled on `days` days. */
function summary(frames: number, days: number, over: Partial<ApiModelSummary> = {}): ApiModelSummary {
  return {
    n_audits: frames,
    by_day: Array.from({ length: days }, (_, i) => ({ day: `2026-12-${10 + i}` })) as ApiModelSummary["by_day"],
    kpis: {
      sku_identification_accuracy: { value: 25 / 27, ci: [0.766, 0.991], target: [">=", 0.8], met: true, n: 27 },
      minor_error_rate: { value: 0.1, exact_or_minor: 7 / 9, target: [">=", 0.75], met: true, n: 9 },
    },
    // 52 rows of one product in one frame: 4 really there, of which 1 was called empty; 48 absent on both sides
    presence: { agree: stat(51 / 52, 52), false_empty: stat(1 / 49, 49), missed_empty: stat(0, 48) },
    confusion: { rows: [], cols: [], cells: {} },
    sku_names: {},
    ...over,
  } as ApiModelSummary;
}

test("enough samples takes 10 frames, 2 days and 20 units", () => {
  assert.equal(enoughSamples({ frames: 9, days: 2, true_units: 50 }), false);
  assert.equal(enoughSamples({ frames: 10, days: 1, true_units: 50 }), false);
  assert.equal(enoughSamples({ frames: 10, days: 2, true_units: 19 }), false);
  assert.equal(enoughSamples({ frames: 10, days: 2, true_units: 20 }), true);
  assert.equal(enoughSamples({}), false);
});

test("the sample sentence says how many frames on how many days, and what it takes", () => {
  assert.equal(sampleText(2, 1), "2 labelled frames on 1 day: too few to judge, it takes 10 frames on 2 days.");
  assert.equal(sampleText(1, 1), "1 labelled frame on 1 day: too few to judge, it takes 10 frames on 2 days.");
  assert.equal(sampleText(413, 15), "413 labelled frames on 15 days.");
  assert.equal(sampleText(0, 0), "No labelled frame of this version yet.");
});

test("with few samples the three numbers are counts: no percent, no target, no verdict", () => {
  const got = headlines(summary(2, 1));
  assert.deepEqual(
    got.map((h) => [h.key, h.title, h.value, h.tone]),
    [
      ["name", "Right name", "25 of 27 boxes", "none"],
      ["count", "Right count, within 2", "7 of 9 counts", "none"],
      ["seen", "Seen when it is there", "3 of 4 products", "none"],
    ]
  );
  assert.ok(!JSON.stringify(got).includes("%"));
});

test("with enough samples they are percents with the interval, the target and whether it is met", () => {
  const data = summary(40, 3);
  data.kpis.minor_error_rate = { value: 0.1, exact_or_minor: 0.7, target: [">=", 0.75], met: false, n: 100 };
  data.presence = { agree: stat(0.9, 100), false_empty: stat(0.05, 60), missed_empty: stat(0, 60) };
  const [name, counted, seen] = headlines(data);
  assert.deepEqual(name, {
    key: "name",
    title: "Right name",
    value: "92.6%",
    detail: "95% interval 77–99% · target 80%",
    tone: "met",
  });
  assert.deepEqual([counted.value, counted.detail, counted.tone], ["70.0%", "exact + minor, target 75%", "missed"]);
  assert.deepEqual([seen.value, seen.detail, seen.tone], ["92.5%", "37 of 40 products", "none"]);
});

test("a number of fewer than 20 stays a count however many frames there are", () => {
  const [name, counted] = headlines(summary(40, 3));
  assert.equal(name.value, "92.6%");
  assert.equal(counted.value, "7 of 9 counts");
});

test("an interval whose ends are the same is not written", () => {
  const data = summary(40, 3);
  data.kpis.sku_identification_accuracy = { value: 1, ci: [1, 1], target: [">=", 0.8], met: true, n: 30 };
  assert.equal(headlines(data)[0].detail, "target 80%");
});

test("a number with nothing to divide by is a dash, and so is one an older backend does not send", () => {
  const data = summary(0, 0, { presence: undefined });
  data.kpis.sku_identification_accuracy = { value: null, target: [">=", 0.8], met: null, n: 0 };
  data.kpis.minor_error_rate = { value: null, target: [">=", 0.75], met: null, n: 0 };
  assert.deepEqual(
    headlines(data).map((h) => [h.value, h.detail, h.tone]),
    [["—", "", "none"], ["—", "", "none"], ["—", "", "none"]]
  );
});

test("what went wrong is written on the product really there", () => {
  const data = summary(2, 1, {
    confusion: {
      rows: [],
      cols: [],
      cells: {
        "a|a": 5, // right
        "b|a": 1,
        "MISSED|a": 2,
        "UNRECOGNIZED|a": 1,
        "b|NOT_PRODUCT": 3,
        "c|OTHER_GOODS": 1,
        "UNRECOGNIZED|OTHER_GOODS": 4, // another brand left unnamed: right
        "UNRECOGNIZED|NOT_PRODUCT": 1, // no product name was given to anything
      },
    },
    sku_names: { b: "Sour Cream & Onion 150g" },
  });
  assert.deepEqual(wentWrong(data), [
    { sku: "a", text: "1 read as Sour Cream & Onion 150g" },
    { sku: "a", text: "2 not seen" },
    { sku: "a", text: "1 given no name" },
    { sku: "b", text: "3 on something else" },
    { sku: "c", text: "1 on something else" },
  ]);
});
