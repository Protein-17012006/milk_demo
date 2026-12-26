import { test } from "node:test";
import assert from "node:assert/strict";
import { measuredText } from "./model-measured.ts";

const score = (over = {}) => ({
  state: "full", right: 70, of: 100, too_hidden_to_name: 25, photos: 40, photos_with_goods: 37,
  from: "2026-12-10", to: "2026-12-18", likely_by_day: [0.6, 0.8], labelled_by: { agent: 33, person: 4 }, people: 1, ...over,
});
const day = (over = {}) => ({ day: "2026-12-11", version: "v2", photos_not_marked: 2, ...over });
const page = (over = {}) => ({
  live_version: "v2", score: score(), trust: { boxes_not_judged: 12 },
  days: [day(), day({ day: "2026-12-09", photos_not_marked: 9 }), day({ version: "v1", photos_not_marked: 9 })],
  ...over,
}) as never;

test("the sentences carry the score's own numbers and the rules of the count", () => {
  assert.deepEqual(measuredText(page()), [
    "A person or an AI agent names every unit in a photo, then the names are compared with what the model counted.",
    "42 photos were labelled, 10–18 Dec, and 37 of them count. 3 show no goods. In 2 the missed units were not marked.",
    "The score is counted on the newest stretch of labelling, at most 14 days, in which one labeller did at least 85% of the photos: two people mark missed units differently.",
    "25 more units were too hidden for anyone to name. All were missed. Counting them, it is 56 of 100.",
    "12 boxes could not be judged and are left out.",
    "The likely range is worked out over days, not photos: photos of one day look alike.",
  ]);
});

test("one of a thing is said as one", () => {
  const lines = measuredText(page({ score: score({ too_hidden_to_name: 1, photos: 1, photos_with_goods: 1 }), trust: { boxes_not_judged: 1 }, days: [day({ photos_not_marked: 1 })] }));
  assert.ok(lines.includes("2 photos were labelled, 10–18 Dec, and 1 of them counts. In 1 the missed units were not marked."));
  assert.ok(measuredText(page({ score: score({ photos: 37 }), days: [] })).includes("37 photos were labelled, 10–18 Dec."));
  assert.ok(lines.includes("1 more unit was too hidden for anyone to name. It was missed. Counting it, it is 69 of 100."));
  assert.ok(lines.includes("1 box could not be judged and is left out."));
});

test("without a score only how it is measured is said", () => {
  const none = [
    "A person or an AI agent names every unit in a photo, then the names are compared with what the model counted.",
    "The score is counted on the newest stretch of labelling, at most 14 days.",
  ];
  assert.deepEqual(measuredText(page({ score: null, trust: null })), none);
  const empty = score({ state: "none", photos: 0, photos_with_goods: 0, too_hidden_to_name: 0, likely_by_day: null, from: null, to: null });
  assert.deepEqual(measuredText(page({ score: empty, trust: null, days: [] })), none);
});

test("before there is a score, labelled photos that do not count are told too", () => {
  const few = score({ state: "none", photos: 7, photos_with_goods: 7, likely_by_day: null, from: "2026-11-28", to: "2026-12-04" });
  const days = [day({ day: "2026-12-03", photos_not_marked: 16 }), day({ day: "2026-11-29", photos_not_marked: 63 }), day({ day: "2026-12-05", photos_not_marked: 5 })];
  const said = (over: object, rows: object[] = days) => measuredText(page({ score: { ...few, ...over }, trust: null, days: rows }))[1];
  // every day of the live version, also one after the newest photo that counts
  assert.equal(said({}), "7 photos count so far. In 84 labelled photos the missed units were not marked.");
  assert.equal(said({ photos: 8 }, []), "7 photos count so far. 1 labelled photo shows no goods.");
  assert.equal(said({ photos: 0, photos_with_goods: 0, from: null, to: null }, [day({ photos_not_marked: 1 })]), "0 photos count so far. In 1 labelled photo the missed units were not marked.");
});

test("one labeller's 85% is said only when the labels show it", () => {
  const rule = (over: object) => measuredText(page({ score: score(over) }))[2];
  const one = "The score is counted on the newest stretch of labelling, at most 14 days, in which one labeller did at least 85% of the photos: two people mark missed units differently.";
  const shared = "The score is counted on the newest labelled days, at most 14. No one labeller did 85% of these photos, so their work is counted together.";
  assert.equal(rule({ labelled_by: { person: 37 }, people: 1 }), one);
  assert.equal(rule({ labelled_by: { agent: 33, person: 4 }, people: 2 }), one);
  assert.equal(rule({ labelled_by: { agent: 20, person: 17 }, people: 1 }), shared);
  // several people: which one did how many is not sent
  assert.equal(rule({ labelled_by: { person: 37 }, people: 2 }), "The score is counted on the newest stretch of labelling, at most 14 days.");
});
