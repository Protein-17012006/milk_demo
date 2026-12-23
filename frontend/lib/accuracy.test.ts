// The accuracy part of the Model page: what counts as enough samples, the three numbers and what went wrong.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelSummary, ApiStat } from "./api-types";
import { enoughSamples, headlines, menuOptions, noneRated, productRows, sampleText, summaryQuery } from "./accuracy.ts";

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
  assert.equal(sampleText(0, 0, "14"), "No labelled frame in the last 14 days.");
  assert.equal(sampleText(0, 0, "all"), "No labelled frame yet.");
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

test("what went wrong is written on the product really there, the biggest mistake first", () => {
  const data = summary(2, 1, {
    per_sku: [],
    confusion: {
      rows: [],
      cols: [],
      cells: {
        "a|a": 5, // right
        "b|a": 1,
        "MISSED|a": 12,
        "UNRECOGNIZED|a": 2,
        "b|NOT_PRODUCT": 2,
        "c|OTHER_GOODS": 1,
        "UNRECOGNIZED|OTHER_GOODS": 4, // another brand left unnamed: right
        "UNRECOGNIZED|NOT_PRODUCT": 1, // no product name was given to anything
      },
    },
    sku_names: { a: "Slide Cheese 145g", b: "Slide Sour Cream & Onion 150g", c: "Other" },
  });
  assert.deepEqual(Object.fromEntries(productRows(data).map((r) => [r.sku, r.wrong])), {
    a: ["12 not seen", "2 given no name", "1 read as Sour Cream & Onion 150g"],
    b: ["2 boxes on other goods"],
    c: ["1 box on other goods"],
  });
});

test("the start both names share is left out, but never down to a size alone", () => {
  const read = (truth: string, said: string) => {
    const data = summary(2, 1, { per_sku: [], confusion: { rows: [], cols: [], cells: { "said|truth": 1 } }, sku_names: { truth, said } });
    return productRows(data)[0].wrong[0];
  };
  assert.equal(read("Slide Cheese 145g", "Slide Cheese 75g"), "1 read as Cheese 75g");
  assert.equal(read("Vinamilk Original 180ml", "Slide Cheese 145g"), "1 read as Slide Cheese 145g");
  assert.equal(read("Slide Cheese", "Slide Cheese"), "1 read as Slide Cheese");
});

test("a list where nothing is rated says so once, not on every row", () => {
  const row = (badge?: "insufficient" | "high") => ({ badge });
  assert.equal(noneRated([row("insufficient"), row("insufficient"), row()]), true);
  assert.equal(noneRated([row("insufficient"), row("high")]), false);
  assert.equal(noneRated([row()]), false); // an older backend sends no badge
});

test("thousands are written the same way on both sides of \"of\"", () => {
  const data = summary(40, 3);
  data.presence = { agree: stat(1, 2000), false_empty: stat(70 / 1000, 1000), missed_empty: stat(0, 0) };
  assert.equal(headlines(data)[2].detail, "1,930 of 2,000 products");
});

test("products with most mistakes come first, as counts while there are few samples", () => {
  const sku = (sku_id: string, over: object) => ({
    sku_id, model_units: 4, true_units: 4, id_accuracy: 1, found_right: 1, frames: 2, days: 1, badge: "insufficient", ...over,
  });
  const data = summary(2, 1, {
    per_sku: [
      sku("a", {}),
      sku("b", { model_units: 3, true_units: 4, id_accuracy: 1, found_right: 0.75 }),
      sku("c", { model_units: 0, true_units: 2, id_accuracy: null, found_right: 0 }),
    ] as ApiModelSummary["per_sku"],
    confusion: { rows: [], cols: [], cells: { "MISSED|b": 1, "MISSED|c": 2 } },
    sku_names: { a: "Apple", b: "Berry", c: "Cream" },
  });
  assert.deepEqual(productRows(data), [
    { sku: "c", name: "Cream", named: "—", found: "0 of 2", wrong: ["2 not seen"], badge: "insufficient" },
    { sku: "b", name: "Berry", named: "3 of 3", found: "3 of 4", wrong: ["1 not seen"], badge: "insufficient" },
    { sku: "a", name: "Apple", named: "4 of 4", found: "4 of 4", wrong: [], badge: "insufficient" },
  ]);
});

test("a product with enough samples of its own shows percents, and a dash for what an older backend leaves out", () => {
  const data = summary(30, 3, {
    per_sku: [
      { sku_id: "a", model_units: 25, true_units: 20, id_accuracy: 0.8, found_right: 0.9, frames: 12, days: 2 },
      { sku_id: "b", model_units: 5, true_units: 5, id_accuracy: 1 },
    ] as ApiModelSummary["per_sku"],
  });
  assert.deepEqual(
    productRows(data).map((r) => [r.named, r.found]),
    [["80.0%", "90.0%"], ["5 of 5", "—"]]
  );
});

test("the menu choice says what to ask the summary for", () => {
  assert.deepEqual(summaryQuery("live", "v2"), { choice: "live", days: 0, version: "v2" });
  assert.equal(summaryQuery("live", undefined), null); // the versions are not read yet
  assert.deepEqual(summaryQuery("live", null), { choice: "14", days: 14 }); // no live version to be had
  assert.deepEqual(summaryQuery("14", undefined), { choice: "14", days: 14 });
  assert.deepEqual(summaryQuery("all", "v2"), { choice: "all", days: 0 });
  assert.deepEqual(summaryQuery("v1", "v2"), { choice: "v1", days: 0, version: "v1" });
});

test("the menu lists the live version, the two ranges and the older versions with labelled frames", () => {
  assert.deepEqual(menuOptions("v2", ["v2", "v1", "unknown"]), [
    { value: "live", label: "Live version" },
    { value: "14", label: "Last 14 days" },
    { value: "all", label: "All time" },
    { value: "v1", label: "v1" },
    { value: "unknown", label: "Before versions were recorded" },
  ]);
  assert.equal(menuOptions(null, [])[0].value, "14");
});

test("a mistake on a product without a row of its own still gets a line", () => {
  const data = summary(2, 1, {
    per_sku: [],
    confusion: { rows: [], cols: [], cells: { "a|x": 1, "MISSED|y": 2 } },
    sku_names: { a: "Cheese", x: "Original" },
  });
  assert.deepEqual(
    productRows(data).map((r) => [r.name, r.named, r.found, r.wrong]),
    [
      ["y", "—", "—", ["2 not seen"]],
      ["Original", "—", "—", ["1 read as Cheese"]],
    ]
  );
});
