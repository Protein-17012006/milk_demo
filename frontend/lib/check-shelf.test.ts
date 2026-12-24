// Unit tests for "Check the shelf" (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { checkText, isDoubted, seenAgain } from "./check-shelf.ts";

const camera = (last_visible_at: string) => [{ camera_id: "C1", store_id: "S1", visible: true, since: null, last_visible_at, open_time: "06:00", close_time: "22:00" }];
const milk = (capture_timestamp: string | null, stock_status: "OOS" | "LOW" | "IN_STOCK" | "NOT_IN_VIEW" | null = "OOS") => ({ sku_id: "TH", stock_status, capture_timestamp });
const change = (type: "OOS" | "LOW_STOCK" | "DEPLETED" | "RESTOCKED", at: string, store_id = "S1", sku_id = "TH") => ({ type, at, store_id, sku_id });
const READ = camera("2026-12-18T16:40:29+07:00");

test("counted 0, and the camera saw it again since: somebody should look", () => {
  // 18 Dec 2026: a pack of milk lay flat on the cans. It was counted out at 06:35 and still found in the photo of 16:35.
  assert.deepEqual(seenAgain(milk("2026-12-18T16:35:28+07:00"), [change("OOS", "20261218-0635")], READ), {
    outAt: "2026-12-18T06:35:00+07:00",
    seenAt: "2026-12-18T16:35:28+07:00",
    lately: true,
  });
});

test("a product that really ran out was last seen before it was counted out", () => {
  assert.equal(seenAgain(milk("2026-12-18T16:28:10+07:00"), [change("OOS", "20261218-1630")], READ), null);
  // the two empty checks that count it out take ten minutes: a photo between them is not a new sight of it
  assert.equal(seenAgain(milk("2026-12-18T16:36:00+07:00"), [change("OOS", "20261218-1630")], READ), null);
  assert.notEqual(seenAgain(milk("2026-12-18T16:40:20+07:00"), [change("OOS", "20261218-1630")], READ), null);
});

test("seen hours ago is still told that day, but it is no reason to call it one to check", () => {
  // of 34,940 photos of 27 days: a label that stayed all day would have covered 69% of the time at 0, half an hour covers 17%
  const at = (seen: string, out = "20261218-0635", read = READ) => seenAgain(milk(seen), [change("OOS", out)], read)?.lately;
  assert.equal(at("2026-12-18T16:11:00+07:00"), true);
  assert.equal(at("2026-12-18T09:00:00+07:00"), false);
  assert.equal(at("2026-12-17T21:00:00+07:00", "20261217-1200"), undefined); // another day: nothing is told
  // the night does not count: seen at 21:50, read again at 06:05
  assert.notEqual(seenAgain(milk("2026-12-17T21:50:00+07:00"), [change("OOS", "20261217-1200")], camera("2026-12-18T06:05:00+07:00")), null);
});

test("without the facts it is out of stock, as the backend says", () => {
  const seen = "2026-12-18T16:35:28+07:00";
  assert.equal(seenAgain(milk(seen), [], READ), null); // the changes are not read, or do not go back so far
  assert.equal(seenAgain(milk(null), [change("OOS", "20261218-0635")], READ), null);
  assert.equal(seenAgain(milk(seen), [change("OOS", "20261218-0635")], []), null);
  assert.equal(seenAgain(milk(seen), [change("RESTOCKED", "20261218-0915"), change("OOS", "20261218-0635")], READ), null);
  assert.equal(seenAgain(milk(seen), [change("OOS", "20261218-0635", "S1", "Cheese")], READ), null);
  // one count of two shelves: which of them the camera saw is not told
  assert.equal(seenAgain(milk(seen), [change("OOS", "20261218-0635"), change("LOW_STOCK", "20261217-0635", "S2")], READ), null);
  for (const status of ["LOW", "IN_STOCK", "NOT_IN_VIEW", null] as const) assert.equal(seenAgain(milk(seen, status), [change("OOS", "20261218-0635")], READ), null);
});

const again = { outAt: "2026-12-18T06:35:00+07:00", seenAt: "2026-12-18T16:35:28+07:00", lately: true };

test("what to make of it in one sentence; what is long past is only told", () => {
  assert.equal(checkText(again, new Date("2026-12-18T16:42:00+07:00")), "May still be there: the camera saw it at 16:35");
  assert.equal(checkText({ ...again, lately: false }, new Date("2026-12-18T19:42:00+07:00")), "The camera saw it again at 16:35");
  assert.equal(checkText(again, new Date("2026-12-24T10:00:00+07:00")), "The camera still saw it at 16:35 on 18 Dec");
});

test("only the change that counted it out is doubted", () => {
  assert.equal(isDoubted(change("OOS", "20261218-0635"), again), true);
  assert.equal(isDoubted(change("OOS", "20261217-0635"), again), false);
  assert.equal(isDoubted(change("LOW_STOCK", "20261218-0635"), again), false);
  assert.equal(isDoubted(change("OOS", "20261218-0635"), null), false);
});
