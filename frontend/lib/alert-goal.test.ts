// Which alerts the team is asked about, in which order, and when it is enough (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent, ApiShelfEventsResponse, ShelfVerdict } from "./api-types.ts";
import { alertDays, alertGoal, alertsQuery, askOrder, countText, endWords, GOAL, readAlerts, alertLine, alertQuestion, TOO_FEW } from "./alert-goal.ts";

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

test("what an alert asks, by the rule the backend raises it with", () => {
  assert.equal(alertQuestion("LOW_STOCK"), "In the After photo, are only 1 or 2 left?");
  assert.equal(alertQuestion("OOS"), "In the After photo, is none left?");
  assert.equal(alertQuestion("DEPLETED"), "From Before to After, did it fall by 3 or more?");
});

test("the line under the two photos of the card says what happened, to which product and when", () => {
  const now = new Date("2026-12-25T02:20:00+07:00");
  const alert = { sku_name: "Slide Original 145g", at: "20261218-1515" };
  assert.equal(alertLine({ ...alert, type: "LOW_STOCK" }, now), "Slide Original 145g ran low, 15:15, 18 Dec");
  assert.equal(alertLine({ ...alert, type: "OOS" }, now), "Slide Original 145g ran out, 15:15, 18 Dec");
  assert.equal(alertLine({ ...alert, type: "DEPLETED" }, now), "The count of Slide Original 145g fell, 15:15, 18 Dec");
  // the same day: the time alone
  assert.equal(alertLine({ ...alert, type: "OOS" }, new Date("2026-12-18T16:42:00+07:00")), "Slide Original 145g ran out, 15:15");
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
    title: "No more alerts to review.",
    note: "6 of 10 answers so far.",
  });
  assert.deepEqual(endWords({ state: "few", answered: 0, right: 0, left: 10 }, 0), { title: "No alerts to review.", note: null });
});

/** A list of alerts in pages, the first under "", each with the answers given; says which pages were asked for. */
function pages(held: Record<string, [ShelfVerdict[], number, string | null]>) {
  const asked: string[] = [];
  const read = async (query: { days: number; kind: "alerts"; limit: number; cursor?: string }) => {
    assert.deepEqual([query.days, query.kind, query.limit], [21, "alerts", 200]);
    const at = query.cursor ?? "";
    asked.push(at);
    const [verdicts, waiting, next_cursor] = held[at];
    return { items: alerts(verdicts, waiting), next_cursor } as ApiShelfEventsResponse;
  };
  return { asked, read };
}

test("while answers are missing, the older pages are read one after the other", async () => {
  const five: ShelfVerdict[] = ["right", "right", "unsure", "wrong", "right"];
  const list = pages({ "": [[], 200, "b"], b: [five, 195, "c"], c: [[...five, ...five], 190, "d"], d: [five, 0, null] });
  const got = await readAlerts(list.read, 21);
  assert.deepEqual(list.asked, ["", "b", "c"]); // twelve answers: enough
  assert.equal(got.items.length, 600);
  assert.equal(got.next_cursor, "d"); // the window goes on from here
  assert.equal(alertGoal(got.items, true).answered, 12);
});

test("with the answers on the first page, or no older page, it is one read", async () => {
  const ten: ShelfVerdict[] = Array(10).fill("right");
  const answered = pages({ "": [ten, 190, "b"] });
  await readAlerts(answered.read, 21);
  assert.deepEqual(answered.asked, [""]);
  const short = pages({ "": [[], 159, null] });
  assert.equal((await readAlerts(short.read, 21)).next_cursor, null);
  assert.deepEqual(short.asked, [""]);
});

test("the window opened with too few alerts to ever reach the answers says what the card says", () => {
  const few = alertGoal(alerts([], 3), false);
  assert.equal(few.state, "few");
  assert.equal(TOO_FEW, "Too few alerts in the camera's last 14 days to say. It takes 10.");
  assert.deepEqual(endWords(few, 3, true), { title: "Are the alerts right?", note: TOO_FEW });
  assert.equal(endWords(few, 3).title, "No more alerts to review."); // they ran out on the way
  assert.equal(endWords(few, 0, true).title, "No alerts to review.");
  assert.equal(endWords(alertGoal(alerts(Array(10).fill("right"), 0), false), 10, true).title, "10 of 10 alerts were right.");
});
