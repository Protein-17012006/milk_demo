// The photos of the next alert, read ahead (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { photoAhead } from "./photo-ahead.ts";

function reads(answers: (string | Error)[]) {
  let n = 0;
  return {
    load: () => {
      const a = answers[n++];
      return a instanceof Error ? Promise.reject(a) : Promise.resolve(a);
    },
    count: () => n,
  };
}

test("the next one is read once, and is there when its turn comes", async () => {
  const p = photoAhead<string>(() => false);
  const r = reads(["two"]);
  await p.ahead("2", r.load);
  await p.ahead("2", r.load);
  assert.equal(await p.take("2", r.load), "two");
  assert.equal(r.count(), 1);
});

test("another change than the one read ahead, and a second asking, are new reads", async () => {
  const p = photoAhead<string>(() => false);
  const r = reads(["two", "nine", "two again"]);
  await p.ahead("2", r.load);
  assert.equal(await p.take("9", r.load), "nine");
  await p.take("2", r.load);
  assert.equal(await p.take("2", r.load), "two again");
});

test("a read ahead that failed is tried again, unless the change is gone", async () => {
  const p = photoAhead<string>((e) => (e as Error).message === "gone");
  const failed = reads([new Error("network"), "now"]);
  await p.ahead("2", failed.load).catch(() => {});
  assert.equal(await p.take("2", failed.load), "now");
  const gone = reads([new Error("gone"), "never"]);
  await p.ahead("3", gone.load).catch(() => {});
  await assert.rejects(p.take("3", gone.load), /gone/);
  assert.equal(gone.count(), 1);
});

test("links that are old are read anew", async () => {
  let clock = 0;
  const p = photoAhead<string>(() => false, () => clock);
  const r = reads(["old", "new"]);
  await p.ahead("2", r.load);
  clock = 11 * 60_000;
  assert.equal(await p.take("2", r.load), "new");
});
