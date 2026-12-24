// The Dashboard's "Over time" block in words (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiKpiResponse } from "./api-types";
import { DEFAULT_DAYS, PERIODS, openingDays, emptyPeriodText, hasLine, measuredText, noChangeText, periodFigures, pointsText, previousText } from "./over-time.ts";

const kpi = (over: Partial<ApiKpiResponse> = {}): ApiKpiResponse =>
  ({
    osa: { value: 0.81, previous: 0.768, blocked_reason: null },
    restock_rate: { units_per_day: 9.9, previous_units_per_day: 13.6, change_pct: -27, measured_days: 9, blocked_reason: null },
    period: { oos_started: 3, avg_units: 11.4 },
    coverage: { measured_hours: 9.5, open_hours: 12.5, display_away_hours: 0 },
    ...over,
  }) as ApiKpiResponse;

const NOW = new Date("2026-12-18T16:43:00+07:00");
const short = (k: ApiKpiResponse | null) => periodFigures(k, 14, NOW).map((f) => [f.tab, f.label, f.value, f.unit, f.change]);

test("the periods on offer, 14 days first", () => {
  assert.deepEqual(
    PERIODS.map((p) => [p.days, p.label]),
    [[1, "Today"], [7, "Last 7 days"], [14, "Last 14 days"], [90, "Last 90 days"]]
  );
  assert.equal(DEFAULT_DAYS, 14);
});

test("four figures, in order, with what each measures", () => {
  assert.deepEqual(short(kpi()), [
    ["osa", "On-shelf availability", "81%", "", "4.2 points higher than 21 Nov to 4 Dec"],
    ["oos", "Times out of stock", "3", "", ""],
    ["restock_volume", "Restocked", "9.9", "units a day", "was 13.6 from 21 Nov to 4 Dec"],
    ["total_stock", "Units on the shelf", "11.4", "on average", ""],
  ]);
  assert.deepEqual(
    periodFigures(kpi(), 14, NOW).map((f) => f.explain),
    [
      "How often a product this store tracks had at least 1 unit, in opening hours.",
      "How many times a product this store tracks ran out.",
      "Units put back on the shelf, for each day that was measured.",
      "All products this store tracks together, at an average reading.",
    ]
  );
});

test("nothing counted is a dash; 0 is a number", () => {
  const dashes = [
    ["osa", "On-shelf availability", "—", "", ""],
    ["oos", "Times out of stock", "—", "", ""],
    ["restock_volume", "Restocked", "—", "", ""],
    ["total_stock", "Units on the shelf", "—", "", ""],
  ];
  assert.deepEqual(short(null), dashes);
  const zero = kpi({ osa: { value: 0, previous: 0.04, blocked_reason: null }, period: { oos_started: 0, avg_units: 0 } });
  assert.deepEqual(short(zero)[0], ["osa", "On-shelf availability", "0%", "", "4 points lower than 21 Nov to 4 Dec"]);
  assert.equal(short(zero)[1][2], "0");
  assert.equal(short(zero)[3][2], "0");
});

test("a backend without period leaves its two figures as dashes", () => {
  const old = short(kpi({ period: undefined }));
  assert.deepEqual([old[1][2], old[3][2], old[3][3]], ["—", "—", ""]);
  assert.equal(old[0][2], "81%");
});

test("how much of the period was measured", () => {
  assert.equal(measuredText(kpi(), 14), "Measured on 9 of 14 days");
  assert.equal(measuredText(kpi(), 1), "Measured 9.5 of 12.5 open hours");
  assert.equal(measuredText(null, 14), null);
  assert.equal(measuredText(kpi({ coverage: null }), 1), null);
  const rate = { units_per_day: 2, previous_units_per_day: null, change_pct: null, blocked_reason: null };
  assert.equal(measuredText(kpi({ restock_rate: rate }), 14), null); // older backends do not say how many days
  const noHours = { ...rate, measured_days: 0, blocked_reason: "no_hours" as const };
  assert.equal(measuredText(kpi({ restock_rate: noHours }), 14), null);
});

test("an empty period says why, and when the last reading was", () => {
  const now = new Date("2027-01-05T10:00:00+07:00");
  const last = "2026-12-18T16:40:00+07:00";
  assert.equal(emptyPeriodText(kpi(), 14, last, now), "No reading in the last 14 days. The last was at 16:40, 18 Dec.");
  assert.equal(emptyPeriodText(kpi(), 7, null, now), "No reading in the last 7 days.");
  assert.equal(emptyPeriodText(null, 1, last, now), "No reading today. The last was at 16:40, 18 Dec.");
  assert.equal(
    emptyPeriodText(kpi({ osa: { value: null, previous: null, blocked_reason: "no_hours" } }), 14, last, now),
    "Opening hours are not set, so nothing is measured. An administrator sets them in Settings."
  );
});

test("with a reading inside the period it does not claim there was none", () => {
  const now = new Date("2026-12-23T10:00:00+07:00");
  assert.equal(emptyPeriodText(kpi(), 14, "2026-12-10T09:00:00+07:00", now), "Nothing was measured for this choice.");
  assert.equal(emptyPeriodText(kpi(), 1, "2026-12-23T09:00:00+07:00", now), "Nothing was measured for this choice.");
  assert.equal(emptyPeriodText(kpi(), 14, "2026-12-09T09:00:00+07:00", now), "No reading in the last 14 days. The last was at 09:00, 9 Dec.");
});

test("a choice never counted is four dashes and no line, even when an older backend sends zeros", () => {
  const none = kpi({
    osa: { value: null, previous: 0.7, blocked_reason: "no_checks" },
    restock_rate: { units_per_day: 0, previous_units_per_day: 3, change_pct: null, measured_days: 9, blocked_reason: null },
    period: { oos_started: 0, avg_units: 0 },
  });
  assert.deepEqual(periodFigures(none, 14, NOW).map((f) => [f.value, f.unit, f.change]), Array(4).fill(["—", "", ""]));
  const zeros = [{ value: 0 }, { value: 0 }];
  assert.equal(hasLine(zeros, none), false);
  assert.equal(hasLine(zeros, kpi()), true);
  assert.equal(hasLine(zeros, null), true); // the numbers could not be read: the line is all there is
  assert.equal(hasLine([{ value: null }], kpi()), false);
});

test("no change is said only of a period that was measured", () => {
  const now = new Date("2027-01-05T10:00:00+07:00");
  const last = "2026-12-18T16:40:00+07:00";
  const none = kpi({ osa: { value: null, previous: null, blocked_reason: "no_checks" } });
  assert.equal(noChangeText(kpi(), 14, last, now), "No change in this period.");
  assert.equal(noChangeText(null, 14, last, now), "No change in this period."); // the numbers could not be read: the list still was
  assert.equal(noChangeText(none, 14, last, now), "No reading in the last 14 days. The last was at 16:40, 18 Dec.");
});

test("the period before has its dates, and a difference is told in whole words", () => {
  assert.equal(previousText(14, NOW), "21 Nov to 4 Dec");
  assert.equal(previousText(7, NOW), "5 to 11 Dec");
  assert.equal(previousText(1, NOW), "yesterday up to this hour");
  // the day is the store's: 23:30 UTC on the 17th is the 18th there
  assert.equal(previousText(14, new Date("2026-12-17T23:30:00Z")), "21 Nov to 4 Dec");
  assert.equal(pointsText(0.7253, 0.8648), "14 points lower than");
  assert.equal(pointsText(0.51, 0.5), "1 point higher than");
  assert.equal(pointsText(0.5, 0.5002), "the same as");
});

test("a page opens with a period in which the shelf was read: 90 days once the last 14 are empty", () => {
  const read = "2026-12-18T16:40:29+07:00";
  assert.equal(openingDays(read, new Date("2026-12-24T21:40:00+07:00")), 14);
  assert.equal(openingDays(read, new Date("2026-12-31T23:00:00+07:00")), 14); // the last day of it is still among them
  assert.equal(openingDays(read, new Date("2027-01-01T00:10:00+07:00")), 90);
  assert.equal(openingDays(null, new Date("2027-01-01T00:10:00+07:00")), 14);
});
