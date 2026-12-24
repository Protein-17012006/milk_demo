// The small line under a product's name on the shelf, and what is said above an old one (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent } from "./api-types";
import { oldNumbersText, reliabilityNote, restockedText, shelfNote } from "./shelf-notes.ts";

const RUNNING = new Date("2026-12-18T16:43:00+07:00");
const LATER = new Date("2026-12-24T21:40:00+07:00");
const READ = "2026-12-18T16:40:29+07:00";
type Row = Parameters<typeof shelfNote>[0];
const row = (over: Partial<Row>): Row => ({ skuId: "A", status: "LOW", units: 2, notInView: null, check: null, ...over });
const change = (at: string, type: ApiShelfEvent["type"], level_before: number, level_after: number, more = {}) => ({ sku_id: "A", store_id: "S1", at, type, level_before, level_after, ...more });
const GAP = { after_gap: true, gap_from: "20261217-2050", gap_to: "20261218-0635" };

test("counted 0, seen again: both facts, each with its time", () => {
  const check = { outAt: "2026-12-18T06:35:00+07:00", seenAt: "2026-12-18T16:35:28+07:00" };
  const milk = row({ status: "OOS", units: 0, check });
  assert.equal(shelfNote(milk, [], READ, RUNNING), "Counted 0 since 06:35, but the camera saw it at 16:35");
  assert.equal(shelfNote(milk, [], READ, LATER), "18 Dec: counted 0 since 06:35, but the camera saw it at 16:35");
});

test("gone while nobody measured: the two numbers that were read, no word about the hours between", () => {
  const out = row({ status: "OOS", units: 0 });
  assert.equal(shelfNote(out, [change("20261218-0635", "OOS", 4, 0, GAP)], READ, RUNNING), "4 at 20:55 yesterday, 0 at 06:35");
  assert.equal(shelfNote(out, [change("20261218-0635", "OOS", 4, 0, GAP)], READ, LATER), "4 at 20:55 on 17 Dec, 0 at 06:35 on 18 Dec");
  const noon = { after_gap: true, gap_from: "20261218-1210", gap_to: "20261218-1300" };
  assert.equal(shelfNote(out, [change("20261218-1300", "OOS", 4, 0, noon)], READ, RUNNING), "4 at 12:15, 0 at 13:00");
  assert.equal(shelfNote(out, [change("20261218-1300", "OOS", 4, 0, noon)], READ, LATER), "4 at 12:15, 0 at 13:00 on 18 Dec");
  assert.equal(shelfNote(row({}), [change("20261218-0635", "LOW_STOCK", 5, 2, GAP)], READ, RUNNING), "5 at 20:55 yesterday, 2 at 06:35");
});

test("gone or low while the camera counted: when", () => {
  assert.equal(shelfNote(row({ status: "OOS", units: 0 }), [change("20261218-1405", "OOS", 1, 0)], READ, RUNNING), "Ran out at 14:05");
  assert.equal(shelfNote(row({}), [change("20261218-1515", "LOW_STOCK", 3, 2), change("20261218-0915", "LOW_STOCK", 3, 1)], READ, RUNNING), "Went low at 15:15");
  assert.equal(shelfNote(row({}), [change("20261218-1515", "LOW_STOCK", 3, 2)], READ, LATER), "Went low at 15:15 on 18 Dec");
});

test("nothing is said across days nobody measured, for another number, or without a fact", () => {
  const low = change("20261218-1515", "LOW_STOCK", 3, 2);
  assert.equal(shelfNote(row({}), [low], "2026-12-24T21:41:00+07:00", new Date("2026-12-24T21:43:00+07:00")), null); // back after six days
  assert.equal(shelfNote(row({ units: 1 }), [low], READ, RUNNING), null);
  assert.equal(shelfNote(row({}), [change("20261218-1515", "RESTOCKED", 0, 2)], READ, RUNNING), null);
  assert.equal(shelfNote(row({}), [], READ, RUNNING), null);
  assert.equal(shelfNote(row({}), [low], null, RUNNING), null);
  assert.equal(shelfNote(row({}), [low, { ...low, store_id: "S2", at: "20261218-1000" }], READ, RUNNING), null); // two stores make the number
  assert.equal(shelfNote(row({ status: "IN_STOCK", units: 3 }), [low], READ, RUNNING), null);
});

test("a place not in view says since when, and what was seen last", () => {
  const away = row({ status: "NOT_IN_VIEW", units: 6, notInView: { since: "2026-12-18T12:15:00+07:00", lastUnits: 6, lastAt: "2026-12-18T12:10:00+07:00" } });
  assert.equal(shelfNote(away, [], READ, RUNNING), "Since 12:15 · last seen 6 at 12:10");
});

test("a product that was short and is back is named for half an hour", () => {
  const back = row({ status: "IN_STOCK", units: 4 });
  const items = [change("20261218-1645", "RESTOCKED", 0, 4), change("20261218-0635", "OOS", 4, 0)];
  assert.equal(restockedText(back, items, new Date("2026-12-18T16:52:00+07:00")), "Restocked 16:45, now 4");
  assert.equal(restockedText({ ...back, units: 3 }, items, new Date("2026-12-18T17:15:00+07:00")), "Restocked 16:45, now 3");
  assert.equal(restockedText(back, items, new Date("2026-12-18T17:16:00+07:00")), null);
  assert.equal(restockedText(row({ status: "LOW", units: 2 }), items, new Date("2026-12-18T16:52:00+07:00")), null); // its row says Low
  assert.equal(restockedText(back, [change("20261218-1645", "RESTOCKED", 4, 9)], new Date("2026-12-18T16:52:00+07:00")), null); // was never short
  assert.equal(restockedText(back, [], RUNNING), null);
});

test("above numbers that are old: for how long there was no reading", () => {
  const say = (at: string | null, now: string) => oldNumbersText(at, new Date(now));
  assert.equal(say(READ, "2026-12-24T21:40:00+07:00"), "No new reading for 6 days. These are the last numbers.");
  assert.equal(say(READ, "2026-12-19T09:00:00+07:00"), "No new reading since yesterday. These are the last numbers.");
  assert.equal(say(READ, "2026-12-18T19:00:00+07:00"), "No new reading for 2 hours. These are the last numbers.");
  assert.equal(say(READ, "2026-12-18T17:45:00+07:00"), "No new reading for 1 hour. These are the last numbers.");
  assert.equal(say(READ, "2026-12-18T17:15:00+07:00"), "No new reading for 34 minutes. These are the last numbers.");
  assert.equal(say(null, "2026-12-18T17:15:00+07:00"), null);
});

test("how far the count can be trusted is said of the count, not of the goods", () => {
  assert.equal(reliabilityNote("low"), "Count reliability: low");
  assert.equal(reliabilityNote("insufficient"), "Count reliability: not rated");
});
