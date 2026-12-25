import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiModelDay, ApiModelScore, ApiModelTrust } from "./api-types";
import {
  hiddenText,
  labelText,
  likelyText,
  newerText,
  quietText,
  scoreNote,
  singleDays,
  trustLines,
  versionBefore,
} from "./model-score.ts";

const score = (over: Partial<ApiModelScore> = {}): ApiModelScore => ({
  right: 35,
  missed: 12,
  wrong_name: 3,
  of: 50,
  per_100: [70, 24, 6],
  of_100: [70, 24, 6],
  likely_by_day: [0.6617, 0.7383],
  too_hidden_to_name: 0,
  photos_with_goods: 40,
  photos: 44,
  days: 8,
  from: "2026-12-10",
  to: "2026-12-18",
  labelled_by: { person: 8, agent: 32 },
  people: 2,
  newest_labelled_photo: "2026-12-18",
  state: "full",
  ...over,
});

const day = (d: string, right: number, version = "live", state = "scored") =>
  ({ day: d, version, state, per_100: state === "scored" ? [right, 100 - right, 0] : null }) as unknown as ApiModelDay;

test("single days are those of the score, of the live version, and need two", () => {
  const days = [day("2026-12-18", 65.7), day("2026-12-12", 87.8), day("2026-12-10", 17, "old"), day("2026-12-09", 3), day("2026-12-11", 0, "live", "not_marked")];
  assert.deepEqual(singleDays(days, score(), "live"), [66, 88]);
  assert.equal(singleDays(days.slice(0, 1), score(), "live"), null);
});

test("the range and the warning about the labels", () => {
  const days = [day("2026-12-18", 66), day("2026-12-12", 88)];
  assert.equal(
    likelyText(score(), days, "live"),
    "Likely between 66 and 74. Single days: 66 to 88. The labels can be wrong too; this range does not include that."
  );
  assert.equal(likelyText(score(), [], "live"), "Likely between 66 and 74. The labels can be wrong too; this range does not include that.");
  assert.equal(likelyText(score({ likely_by_day: null }), [], "live"), null);
});

test("who labelled the photos", () => {
  assert.equal(
    labelText(score()),
    "40 photos, 10–18 Dec. An AI agent labelled 32, two people 8. Nobody has rechecked the agent's labels yet."
  );
  assert.equal(labelText(score({ labelled_by: { person: 40 }, people: 1 })), "40 photos, 10–18 Dec. A person labelled 40.");
  assert.equal(
    labelText(score({ labelled_by: { agent: 40 }, people: 0 })),
    "40 photos, 10–18 Dec. An AI agent labelled 40. Nobody has rechecked the agent's labels yet."
  );
});

test("newer labels than the score are said", () => {
  assert.equal(newerText(score()), null);
  assert.equal(newerText(score({ newest_labelled_photo: "2026-12-21" })), "Newer labelled photos, up to 21 Dec, are not in this score yet.");
});

test("an early or old score says so", () => {
  assert.equal(scoreNote(score()), null);
  assert.equal(scoreNote(score({ state: "early", days: 4 })), "Early score, 4 days");
  assert.equal(scoreNote(score({ state: "old" })), "Score from photos up to 18 Dec. It may not hold today.");
});

test("a running camera with no question does not mean right", () => {
  const page = { score: score(), questions: [], display: { open_time: "06:00" } };
  assert.equal(
    quietText(page as never, true),
    "Nothing unusual since 06:00 today. That does not mean right: on 10–18 Dec it missed 24 of 100, and nothing here would have shown it."
  );
  assert.equal(quietText(page as never, false), null);
  assert.equal(quietText({ ...page, questions: [{}] } as never, true), null);
  assert.equal(quietText({ ...page, score: score({ state: "none" }) } as never, true), null);
});

test("units too hidden to name are counted apart", () => {
  const groups = [{ key: "back", too_hidden_here: 7 }, { key: "lower", too_hidden_here: 3 }, { key: "something_else", too_hidden_here: 0 }];
  assert.equal(
    hiddenText(score({ too_hidden_to_name: 10 }), groups as never),
    "10 more units were too hidden for anyone to name: 7 in the back row, 3 on the lower shelf. All were missed. Counting them, it is 58 of 100."
  );
  assert.equal(
    hiddenText(score({ too_hidden_to_name: 10 }), null),
    "10 more units were too hidden for anyone to name. All were missed. Counting them, it is 58 of 100."
  );
  // a breakdown that does not add up is not shown
  assert.match(hiddenText(score({ too_hidden_to_name: 11 }), groups as never)!, /name\. All/);
  assert.match(hiddenText(score({ too_hidden_to_name: 1 }), null)!, /^1 more unit was too hidden.*It was missed\. Counting it,/);
  assert.equal(hiddenText(score(), null), null);
});

test("the version before, in three numbers and its days", () => {
  const before = { ...score({ of_100: [50, 40, 10], from: "2026-12-04", to: "2026-12-09" }), version: "v3" };
  assert.deepEqual(versionBefore(before as never, "2026-12-10T11:40:00+07:00"), {
    right: 50,
    missed: 40,
    wrong: 10,
    dates: "4–9 Dec",
    notSplit: true,
  });
  assert.equal(versionBefore({ ...before, of_100: null } as never, null), null);
  assert.equal(versionBefore(before as never, null)!.notSplit, false);
});

const trust = (over: Partial<ApiModelTrust> = {}): ApiModelTrust => ({
  named_right: [1200, 1300],
  weakest: { sku: "bbq", right: 18, of: 22 },
  boxes_not_judged: 0,
  counts_of_one_product_in_one_photo: { exact: 30, low: 20, high: 5, all: 55 },
  said_0_but_it_was_there: { hot: [3, 4], th: [0, 9], bbq: [2, 20] },
  ...over,
});
const NAMES = { bbq: "Slide Barbecue 150g", hot: "Slide Hot & Spicy 160g", th: "TH true MILK Sữa Tươi 180ml" };

test("what you can rely on: the name, the count, zero", () => {
  assert.deepEqual(trustLines(trust(), NAMES), [
    {
      head: "The name.",
      text: "When it counts a unit, the name is right 1,200 times of 1,300. Weakest: Slide Barbecue 150g. Of 22 units it called Barbecue, 18 were.",
    },
    { head: "The count.", text: "More often low than high. Of 55 counts of one product in one photo: 30 exact, 20 low, 5 high." },
    { head: "Zero.", text: "When it says 0 units, the product may still be there: Hot & Spicy was, 3 of 4 times; Barbecue 2 of 20." },
  ]);
});

test("what you can rely on: nothing is claimed without a sample", () => {
  const lines = trustLines(
    trust({
      named_right: [0, 0],
      weakest: null,
      counts_of_one_product_in_one_photo: { exact: 0, low: 0, high: 0, all: 0 },
      said_0_but_it_was_there: {},
    }),
    NAMES
  );
  assert.deepEqual(lines, []);
  const even = trustLines(trust({ counts_of_one_product_in_one_photo: { exact: 1, low: 2, high: 2, all: 5 }, said_0_but_it_was_there: { th: [0, 4] } }), NAMES);
  assert.match(even[1].text, /^As often low as high\./);
  assert.equal(even[2].text, "It said 0 units 4 times for a product on the shelf plan, and the labels found none either.");
});

test("a day that stood out is not quiet", () => {
  const page = { score: score(), questions: [], display: { open_time: "06:00" } };
  for (const kind of ["fell", "product_gone"])
    assert.equal(quietText({ ...page, days: [{ today: true, stood_out: [{ kind }] }] } as never, true), null, kind);
  assert.match(quietText({ ...page, days: [{ today: true, stood_out: [{ kind: "new_version" }] }, { today: false, stood_out: [{ kind: "fell" }] }] } as never, true)!, /^Nothing unusual/);
});

test("a version before with too little to score shows no numbers", () => {
  const before = { ...score({ state: "none" }), version: "v3" };
  assert.equal(versionBefore(before as never, null), null);
});
