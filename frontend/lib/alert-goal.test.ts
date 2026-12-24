// Which alerts the team is asked about, in which order, and when it is enough (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent, ShelfVerdict } from "./api-types.ts";
import { alertDays, alertGoal, alertsQuery, askOrder, countText, endWords, GOAL, rightMeans } from "./alert-goal.ts";

const READ = "2026-12-18T16:40:12+07:00"; // the camera's last reading before it was taken down
const at = (moment: string) => new Date(moment);

test("the window is the camera's last 14 days, whenever the page is opened", () => {
  assert.equal(alertDays(READ, at("2026-12-18T17:00:00+07:00")), 14);
  assert.equal(alertDays(READ, at("2026-12-25T02:20:00+07:00")), 21);
  assert.equal(alertDays(READ, at("2026-12-31T23:59:00+07:00")), 27);
  assert.equal(alertDays(READ, at("2027-01-01T00:01:00+07:00")), 28);
});

test("the API keeps changes for 90 days and is asked for no more", () => {
  assert.equal(alertDays(READ, at("2027-03-04T09:00:00+07:00")), 90);
  assert.equal(alertDays(READ, at("2027-03-05T09:00:00+07:00")), 90);
  assert.equal(alertDays(READ, at("2027-08-01T09:00:00+07:00")), 90);
});

test("without a last reading, or with one ahead of the clock, it is the plain 14 days", () => {
  assert.equal(alertDays(null, at("2026-12-25T02:20:00+07:00")), 14);
  assert.equal(alertDays("", at("2026-12-25T02:20:00+07:00")), 14);
  assert.equal(alertDays("not a time", at("2026-12-25T02:20:00+07:00")), 14);
  assert.equal(alertDays("2026-12-26T00:00:30+07:00", at("2026-12-25T23:59:50+07:00")), 14);
  assert.deepEqual(alertsQuery(21), { days: 21, kind: "alerts", limit: 200 });
});

const alert = (sku_id: string, event_key: string, store_id = "S1") => ({ store_id, sku_id, event_key });

test("each round asks one alert of each product, newest first", () => {
  const newestFirst = [alert("A", "9"), alert("B", "8"), alert("B", "7"), alert("A", "6"), alert("C", "5"), alert("B", "4")];
  assert.deepEqual(
    askOrder(newestFirst).map((a) => a.sku_id + a.event_key),
    ["A9", "B8", "C5", "A6", "B7", "B4"]
  );
  assert.deepEqual(askOrder([]), []);
});

test("the same product in two stores is two products", () => {
  const order = askOrder([alert("A", "9", "S1"), alert("A", "8", "S1"), alert("A", "7", "S2")]);
  assert.deepEqual(order.map((a) => a.store_id + a.event_key), ["S19", "S27", "S18"]);
});

/** Alerts with these answers, and as many without one. */
const alerts = (verdicts: ShelfVerdict[], waiting: number): Pick<ApiShelfEvent, "type" | "verdict">[] => [
  ...verdicts.map((verdict) => ({ type: "LOW_STOCK" as const, verdict })),
  ...Array.from({ length: waiting }, () => ({ type: "OOS" as const })),
];
const many = (verdict: ShelfVerdict, n: number) => Array.from({ length: n }, () => verdict);

test("ten answers are the goal, and Unsure is none of them", () => {
  assert.equal(GOAL, 10);
  assert.deepEqual(alertGoal(alerts([], 76), false), { state: "ask", answered: 0, right: 0, left: 10 });
  assert.deepEqual(alertGoal(alerts(["right", "right", "right", "wrong", "unsure", "unsure"], 70), false), { state: "ask", answered: 4, right: 3, left: 6 });
  assert.deepEqual(alertGoal(alerts([...many("right", 8), ...many("wrong", 2)], 66), false), { state: "done", answered: 10, right: 8, left: 0 });
  assert.deepEqual(alertGoal(alerts([...many("right", 12), ...many("wrong", 2)], 0), false), { state: "done", answered: 14, right: 12, left: 0 });
});

test("too few alerts to reach it: nobody is asked", () => {
  assert.equal(alertGoal(alerts([], 0), false).state, "few");
  assert.equal(alertGoal(alerts(many("right", 4), 5), false).state, "few");
  assert.equal(alertGoal(alerts(many("right", 4), 6), false).state, "ask");
  // older alerts exist past the ones read
  assert.equal(alertGoal(alerts(many("right", 4), 5), true).state, "ask");
});

test("a restock is no alert", () => {
  assert.deepEqual(alertGoal([{ type: "RESTOCKED" }, { type: "RESTOCKED", verdict: "right" }], false), { state: "few", answered: 0, right: 0, left: 10 });
});

test("what Right means, by the rules the backend raises an alert with", () => {
  assert.equal(rightMeans("LOW_STOCK"), "Right means only 1 or 2 were left.");
  assert.equal(rightMeans("OOS"), "Right means none was left.");
  assert.equal(rightMeans("DEPLETED"), "Right means it really fell by 3 or more.");
});

test("how far the answers are, as said on the card and in the window", () => {
  assert.equal(countText({ answered: 0 }, false), "0 of 10 answers");
  assert.equal(countText({ answered: 3 }, false), "3 of 10 answers");
  // asked for more after the ten: no goal to count towards
  assert.equal(countText({ answered: 12 }, true), "12 answers");
});

test("what the window says when it has no alert to show", () => {
  const done = { state: "done", answered: 10, right: 8, left: 0 } as const;
  assert.deepEqual(endWords(done, 76), { title: "8 of 10 alerts were right.", note: "From the camera's last 14 days." });
  assert.equal(endWords({ state: "done", answered: 14, right: 12, left: 0 }, 76).title, "12 of 14 alerts were right.");
  // they ran out before the ten: never "all confirmed", never "0 left"
  assert.deepEqual(endWords({ state: "few", answered: 6, right: 5, left: 4 }, 76), {
    title: "No more alerts to check.",
    note: "6 of 10 answers so far.",
  });
  assert.deepEqual(endWords({ state: "few", answered: 0, right: 0, left: 10 }, 0), { title: "No alerts to check.", note: null });
});
