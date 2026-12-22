// Which answer of a read still counts, and when the Dashboard reads again (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { readStamp, readTurns } from "./read-turn.ts";

test("only the newest read of a key is taken, also when the stamp did not change", () => {
  const take = readTurns();
  const first = take("14|");
  const other = take("7|");
  assert.equal(first(), true);
  const again = take("14|");
  assert.equal(first(), false); // late: a newer read of the same key is out
  assert.equal(again(), true);
  assert.equal(other(), true);
});

test("the Dashboard reads again on a new reading, every half hour and on a new day", () => {
  const at = (time: string) => new Date(`2026-12-23T${time}+07:00`);
  assert.equal(readStamp("", at("10:00:00")), readStamp("", at("10:29:00")));
  assert.notEqual(readStamp("", at("10:29:00")), readStamp("", at("10:30:00")));
  assert.notEqual(readStamp("", at("10:00:00")), readStamp("2026-12-23T10:00:00+07:00", at("10:00:00")));
  assert.notEqual(readStamp("", at("10:00:00")), readStamp("", new Date("2026-12-24T10:00:00+07:00")));
  assert.ok(readStamp("", at("00:10:00")).includes("2026-12-23")); // the day of the store, not of UTC
});
