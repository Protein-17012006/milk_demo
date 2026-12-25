import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelSummary } from "./api-types";
import { csvCell, csvFileName, modelCsv } from "./model-csv.ts";
import { KPI_ORDER } from "./model-ui.ts";

const kpi = (value: number | null, n: number, op = ">=", target = 0.95) => ({ value, n, target: [op, target], met: null });

const summary = {
  n_audits: 40,
  by_day: [1, 2, 3].map((d) => ({ day: `2026-12-1${d}`, audits: 13 })),
  kpis: { sku_identification_accuracy: kpi(0.9, 200), missed_sku_rate: kpi(null, 0, "<=", 0.05) },
} as unknown as ApiModelSummary;

const page = {
  now: "2026-12-25T12:00:00+07:00",
  camera_id: "CAM/1",
  live_version: "v2",
  score: { from: "2026-12-10", to: "2026-12-18" },
  sku_names: { a: "=cmd|x", b: 'Tea, "green"' },
  products: [{ sku: "a", on_the_shelf_plan: true, of: 10, right: 7, missed: 2, called: { b: 1 }, days: 2, by_day: {} }],
  trust: { said_0_but_it_was_there: {} },
  days: [
    { day: "2026-12-18", version: "v2", state: "not_labelled", right: null, missed: null, wrong_name: null, of: null,
      units_middle_hour: null, photos: 0, too_hidden_to_name: null, labelled_by: {} },
  ],
} as never;

test("a cell that would be read as a formula is quoted as text", () => {
  for (const start of ["=", "+", "-", "@", "\t", "\r"]) assert.match(csvCell(`${start}1`), /^"?'/);
  assert.equal(csvCell("80%"), "80%");
  assert.equal(csvCell('Tea, "green"'), '"Tea, ""green"""');
  assert.equal(csvCell(null), "not known");
  assert.equal(csvCell(0), "0");
});

test("the file has every one of the 12 KPIs with its target and sample", () => {
  const lines = modelCsv(page, summary).replace("\uFEFF", "").split("\r\n");
  const start = lines.indexOf("kpi,value,likely_range_95,target,sample,verdict");
  assert.ok(start > 0);
  const kpis = lines.slice(start + 1, lines.indexOf("", start));
  assert.equal(kpis.length, KPI_ORDER.length + 1); // exact and minor together have a row of their own
  assert.equal(kpis[0], "SKU identification (top 50),90.0%,,≥ 95%,200 boxes,");
  assert.ok(kpis.some((l) => l.startsWith("Missed SKU,not known,,≤ 5%,0 SKU rows,")));
  assert.ok(kpis.some((l) => l === "Processing time,not known,,not known,not known,"));
});

test("then the products and the days, unknown where nothing is known", () => {
  const text = modelCsv(page, summary);
  assert.ok(text.startsWith("\uFEFF"));
  assert.ok(text.includes("\r\n'=cmd|x,yes,10,7,2,1,\"Tea, \"\"green\"\" 1\",never said 0\r\n"));
  assert.ok(text.includes("\r\n2026-12-18,v2,not_labelled,not known,not known,not known,not known,not known,0,not known,0,0\r\n"));
});

test("the name of the file carries the camera and the day", () => {
  assert.equal(csvFileName(page), "model-CAM-1-2026-12-25.csv");
});

test("a product never called anything else says none", () => {
  const one = { ...(page as object), products: [{ sku: "b", on_the_shelf_plan: false, of: 3, right: 3, missed: 0, called: {}, days: 1, by_day: {} }] };
  assert.ok(modelCsv(one as never, summary).includes(',no,3,3,0,0,none,never said 0\r\n'));
});

test("who labelled the photos of a day is not 0 when it was not sent", () => {
  const unsaid = { ...(page as object), days: [{ day: "2026-12-18", version: "v2", state: "not_marked", right: null, missed: null,
    wrong_name: null, of: null, units_middle_hour: null, photos: 6, too_hidden_to_name: null, labelled_by: {} }] };
  assert.ok(modelCsv(unsaid as never, summary).includes(",6,not known,not known,not known\r\n"));
});
