// Unit tests for the Label page's words and numbers (run: npm test). Expected values are worked out by hand.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiLabelDid, ApiLabelJob } from "./api-types.ts";
import {
  dayLabel,
  didTiles,
  dueText,
  farText,
  jobCost,
  jobFacts,
  jobTitle,
  leadText,
  nextJob,
  pageEnterStarts,
  vietnamDay,
  WHAT_IT_DOES,
} from "./label-home.ts";

function job(fields: Partial<ApiLabelJob>): ApiLabelJob {
  return {
    kind: "shelf",
    day: "2026-12-04",
    audit_ids: ["AUD-1"],
    frames: 1,
    boxes: 12,
    kept: 0,
    closed: 0,
    asks: 12,
    about: false,
    minutes: 3,
    due: null,
    far: null,
    ...fields,
  };
}

const DID: ApiLabelDid = {
  days: 7,
  answers: 212,
  boxes: 3940,
  frames: 331,
  checks: { same: 27, asked: 29 },
  clean_new: 212,
  min_clean_labels: 300,
};

test("a day is shown as weekday, day and month", () => {
  assert.equal(dayLabel("2026-12-04"), "Fri 4 Dec");
  assert.equal(dayLabel("2026-11-30T06:40:07+07:00"), "Mon 30 Nov");
  assert.equal(dayLabel("2026-02-28"), "Sat 28 Feb");
  assert.equal(dayLabel("2024-02-29"), "Thu 29 Feb");
  assert.equal(dayLabel("2026-01-01"), "Thu 1 Jan");
  assert.equal(dayLabel("not a day"), "not a day");
});

test("today is the day in Vietnam", () => {
  assert.equal(vietnamDay(new Date("2026-12-03T16:59:00Z")), "2026-12-03");
  assert.equal(vietnamDay(new Date("2026-12-03T17:00:00Z")), "2026-12-04"); // midnight in Vietnam
  assert.equal(vietnamDay(new Date("2026-12-03T00:30:00+07:00")), "2026-12-03");
});

test("a job's title says its kind and day; a shelf job of today is today's shelf", () => {
  const today = "2026-12-04";
  assert.equal(jobTitle(job({ kind: "run", day: null }), today), "Questions from the training run");
  assert.equal(jobTitle(job({ kind: "compare", day: null }), today), "Comparison frames");
  assert.equal(jobTitle(job({ kind: "test_day", day: "2026-12-03" }), today), "Test day · Thu 3 Dec");
  assert.equal(jobTitle(job({ kind: "shelf", day: "2026-12-04" }), today), "Today's shelf · Fri 4 Dec");
  assert.equal(jobTitle(job({ kind: "shelf", day: "2026-11-30" }), today), "Shelf · Mon 30 Nov");
  assert.equal(jobTitle(job({ kind: "test_day", day: null }), today), "Test day");
});

test("every kind of job says what it does", () => {
  assert.equal(
    WHAT_IT_DOES.run,
    "Decides what the next model learns. A can nobody answers is greyed out of the training pictures."
  );
  assert.equal(WHAT_IT_DOES.compare, "Helps decide sooner whether the new model version can go live.");
  assert.equal(
    WHAT_IT_DOES.test_day,
    "This day joins the fixed test that every new model must pass before it can go live."
  );
  assert.equal(
    WHAT_IT_DOES.shelf,
    "Keeps the accuracy numbers on the Model page current. Each flavour answer also adds a crop to the colour gallery."
  );
});

test("a job's facts: frames, boxes, then kept and closed only when there are some", () => {
  // `closed` counts the job's waiting frames that will close by themselves (the server's estimate): a frame already
  // closed is no longer in the job
  assert.deepEqual(jobFacts(job({ frames: 31, boxes: 402, kept: 364, closed: 12 })), {
    lead: "31 frames",
    rest: ["402 boxes", "364 kept", "12 with nothing new will close by themselves"],
  });
  assert.deepEqual(jobFacts(job({ frames: 1, boxes: 1, kept: 0, closed: 0 })), { lead: "1 frame", rest: ["1 box"] });
  assert.deepEqual(jobFacts(job({ frames: 2, boxes: 3940, kept: 1, closed: 1 })).rest, [
    "3,940 boxes",
    "1 kept",
    "1 with nothing new will close by itself",
  ]);
});

test("a job's cost: answers, about when estimated, and minutes", () => {
  assert.deepEqual(jobCost(job({ asks: 23, about: false, minutes: 5 })), { answers: "23 answers", time: "about 5 min" });
  assert.deepEqual(jobCost(job({ asks: 38, about: true, minutes: 7 })), {
    answers: "about 38 answers",
    time: "about 7 min",
  });
  assert.deepEqual(jobCost(job({ asks: 1, minutes: 1 })), { answers: "1 answer", time: "about 1 min" });
});

test("the due chip shows the closing time in Vietnam, and only when there is one", () => {
  assert.equal(dueText("2026-12-05T21:00:00+07:00"), "closes Sat 21:00");
  assert.equal(dueText("2026-12-05T14:00:00+00:00"), "closes Sat 21:00");
  assert.equal(dueText("2026-12-05T18:30:00Z"), "closes Sun 01:30");
  assert.equal(dueText(null), null);
  assert.equal(dueText("soon"), "closes soon");
});

test("the far-cans chip only for a number above 0", () => {
  assert.equal(farText(2), "2 cans match no known flavour");
  assert.equal(farText(1), "1 can matches no known flavour");
  assert.equal(farText(0), null);
  assert.equal(farText(null), null);
});

test("the lead line adds up the jobs; with no job nothing waits", () => {
  const jobs = [job({ asks: 23, minutes: 5 }), job({ asks: 38, minutes: 7 }), job({ asks: 14, minutes: 3 })];
  const lead = leadText(jobs);
  assert.equal(`${lead.before}${lead.strong}${lead.after}`, "3 jobs, most useful first: about 75 answers, roughly 15 minutes.");
  assert.equal(lead.strong, "about 75 answers");
  const one = leadText([job({ asks: 1, minutes: 1 })]);
  assert.equal(`${one.before}${one.strong}${one.after}`, "1 job: about 1 answer, roughly 1 minute.");
  assert.deepEqual(leadText([]), { before: "Nothing waits.", strong: "", after: "" });
});

test("what the answers did: three tiles, none showing a null, checks only once asked", () => {
  assert.deepEqual(didTiles(DID), [
    { key: "answers", big: "212", text: "answers from you covered 3,940 boxes on 331 frames" },
    {
      key: "run",
      big: "212 / 300",
      text: "flavour answers towards starting the next training run early",
      bar: 212 / 300,
    },
    { key: "checks", big: "27 of 29", text: "checks gave the same answer as before (kept answers asked again)" },
  ]);
  const quiet = didTiles({ ...DID, answers: 1, boxes: 1, frames: 1, checks: { same: 0, asked: 0 }, clean_new: null });
  assert.deepEqual(quiet, [{ key: "answers", big: "1", text: "answer from you covered 1 box on 1 frame" }]);
  assert.deepEqual(
    didTiles({ ...DID, min_clean_labels: null }).map((t) => t.key),
    ["answers", "checks"]
  );
  assert.equal(didTiles({ ...DID, clean_new: 450 })[1].bar, 1); // past the mark: a full bar
  assert.equal(didTiles({ ...DID, min_clean_labels: 0 })[1].bar, 1);
  for (const tile of didTiles({ ...DID, clean_new: null, min_clean_labels: null })) {
    assert.ok(!/null|undefined|NaN/.test(`${tile.big} ${tile.text}`));
  }
});

test("Enter on the page starts the first job, unless a control of the page has the focus", () => {
  assert.equal(pageEnterStarts(null, "/label/"), true); // nothing focused, or a part of the page that is no control
  // the menu link of this same page: arriving from the menu leaves the focus there
  assert.equal(pageEnterStarts({ tag: "a", path: "/label/" }, "/label/"), true);
  assert.equal(pageEnterStarts({ tag: "a", path: "/label" }, "/label/"), true);
  assert.equal(pageEnterStarts({ tag: "a", path: "/label/" }, "/label"), true);
  // a link elsewhere, a button (a job's own Start), the camera selector, a field: their own Enter
  assert.equal(pageEnterStarts({ tag: "a", path: "/model/" }, "/label/"), false);
  assert.equal(pageEnterStarts({ tag: "a", path: null }, "/label/"), false);
  assert.equal(pageEnterStarts({ tag: "button" }, "/label/"), false);
  assert.equal(pageEnterStarts({ tag: "select" }, "/label/"), false);
  assert.equal(pageEnterStarts({ tag: "input" }, "/label/"), false);
  assert.equal(pageEnterStarts({ tag: "textarea" }, "/label/"), false);
});

test("after a job, the page opens the first job that still has a frame not opened in this run", () => {
  const jobs = [
    job({ kind: "run", audit_ids: ["REV-1", "REV-2"] }),
    job({ kind: "test_day", audit_ids: ["AUD-1", "TRN-1"] }),
    job({ kind: "shelf", audit_ids: ["AUD-2"] }),
  ];
  assert.deepEqual(nextJob(jobs, new Set()), ["REV-1", "REV-2"]);
  assert.deepEqual(nextJob(jobs, new Set(["REV-1", "REV-2"])), ["AUD-1", "TRN-1"]);
  // a frame opened and left pending (its picture failed) is not opened again in the same run
  assert.deepEqual(nextJob(jobs, new Set(["REV-1", "REV-2", "AUD-1"])), ["TRN-1"]);
  assert.equal(nextJob(jobs, new Set(["REV-1", "REV-2", "AUD-1", "TRN-1", "AUD-2"])), null);
  assert.equal(nextJob([], new Set()), null);
});
