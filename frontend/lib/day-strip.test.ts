// The places of the Dashboard's day book and the changes in them (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { changeSlot, dayHeading, readBackTo, stripSlots } from "./day-strip.ts";

const NOW = new Date("2026-12-24T21:55:00+07:00");
const change = (at: string) => ({ at });

test("every day of the period has a place, the last is today on the store's clock", () => {
  const slots = stripSlots(14, NOW);
  assert.equal(slots.length, 14);
  assert.deepEqual([slots[0].key, slots[0].name, slots[0].span], ["2026-12-11", "11 Dec", "on 11 Dec"]);
  assert.deepEqual([slots[13].key, slots[13].current], ["2026-12-24", true]);
  // 23:30 UTC is already the next day in the store
  assert.equal(stripSlots(7, new Date("2026-12-24T23:30:00Z"))[6].key, "2026-12-25");
  assert.equal(stripSlots(90, NOW).length, 90);
  assert.equal(stripSlots(90, NOW)[0].key, "2026-09-26");
});

test("today is 24 hours; those that have not begun are neither measured nor missed", () => {
  const slots = stripSlots(1, NOW);
  assert.equal(slots.length, 24);
  assert.deepEqual([slots[6].key, slots[6].name, slots[6].span], ["20261224-06", "06:00", "from 06:00 to 07:00"]);
  assert.deepEqual(slots.filter((s) => s.ahead).map((s) => s.name), ["22:00", "23:00"]);
  assert.equal(slots.find((s) => s.current)?.name, "21:00");
});

test("a change falls into the same place as the trend's point", () => {
  assert.equal(changeSlot("20261218-1515", 14), "2026-12-18");
  assert.equal(changeSlot("20261218-1515", 1), "20261218-15");
});

test("how far back the changes were read is said only while there are more", () => {
  const items = [change("20261218-1515"), change("20261205-0900")];
  assert.equal(readBackTo(items, true, 14), "2026-12-05");
  assert.equal(readBackTo(items, false, 14), null);
  assert.equal(readBackTo([], true, 14), null);
});

test("a day is called today or yesterday only when it is", () => {
  const running = new Date("2026-12-18T16:43:00+07:00");
  assert.equal(dayHeading("2026-12-18", running), "Today, 18 Dec");
  assert.equal(dayHeading("2026-12-17", running), "Yesterday, 17 Dec");
  assert.equal(dayHeading("2026-12-18", NOW), "18 Dec");
  assert.equal(dayHeading("2026-12-31", new Date("2027-01-01T08:00:00+07:00")), "Yesterday, 31 Dec");
});
