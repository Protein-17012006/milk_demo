// Unit tests for the Label page's words and numbers (run: npm test). Expected values are worked out by hand.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiLabelDid, ApiLabelJob } from "./api-types.ts";
import {
  dayLabel,
  didText,
  dueText,
  farText,
  foldDays,
  foldText,
  headText,
  jobCost,
  jobFacts,
  jobTitle,
  kindSentence,
  mayStart,
  nextJob,
  pageEnterStarts,
  trainingOn,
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

const NOW = new Date("2026-12-23T10:00:00+07:00");
/** Shelf days from 18 Dec back, one job each, as the server sends them. */
const days = (n: number) =>
  Array.from({ length: n }, (_, i) => job({ day: `2026-12-${String(18 - i).padStart(2, "0")}`, audit_ids: [`AUD-${i}`] }));

test("the head counts the frames that wait and says how old the newest day is", () => {
  const jobs = [job({ day: "2026-12-18", frames: 19 }), job({ day: "2026-12-17", frames: 392 })];
  assert.equal(headText(jobs, NOW), "411 frames to label, newest from Fri 18 Dec (5 days ago)");
  assert.equal(headText([job({ day: "2026-12-22", frames: 1 })], NOW), "1 frame to label, newest from Tue 22 Dec (yesterday)");
  // a day is not a time: today's frames are never "10 h ago"
  assert.equal(headText([job({ day: "2026-12-23", frames: 2 })], NOW), "2 frames to label, newest from Wed 23 Dec (today)");
  // the newest day, whatever job comes first; jobs of no day do not hide it
  assert.equal(
    headText([job({ kind: "run", day: null, frames: 3 }), job({ kind: "test_day", day: "2026-12-03" }), job({ day: "2026-12-18" })], NOW),
    "5 frames to label, newest from Fri 18 Dec (5 days ago)"
  );
  assert.equal(headText([job({ kind: "compare", day: null, frames: 3 })], NOW), "3 frames to label");
});

test("with nothing waiting the head says when frames come", () => {
  assert.equal(headText([], NOW), "Nothing to label. New frames come while the camera is on, two every opening hour.");
});

test("the training loop is on when it sends the number of labels it waits for", () => {
  assert.equal(trainingOn({ ...DID, min_clean_labels: 300 }), true);
  assert.equal(trainingOn({ ...DID, min_clean_labels: 0 }), true);
  assert.equal(trainingOn({ ...DID, min_clean_labels: null }), false);
});

test("each kind of job says what it does, true to the training loop", () => {
  assert.equal(
    kindSentence("shelf", false),
    "Each opening hour gives two frames. The scored one counts in the accuracy on Model and in Reliability. The training one changes nothing while training is off; its answers are stored."
  );
  assert.equal(
    kindSentence("shelf", true),
    "Each opening hour gives two frames. The scored one counts in the accuracy on Model and in Reliability. The training one teaches the next model your flavour answers."
  );
  assert.equal(
    kindSentence("run", false),
    "Questions from a training run. Training is switched off, so these answers are stored and change nothing yet."
  );
  assert.equal(kindSentence("run", true), "Decides what the next model learns. A can nobody answers is greyed out of the training pictures.");
  for (const on of [true, false]) {
    assert.equal(kindSentence("compare", on), "Helps decide sooner whether the new model version can go live.");
    assert.equal(kindSentence("test_day", on), "This day joins the fixed test that every new model must pass before it can go live.");
  }
});

test("a row is named by its day, a job without days by its kind", () => {
  assert.equal(jobTitle(job({ day: "2026-12-18" })), "Fri 18 Dec");
  assert.equal(jobTitle(job({ kind: "test_day", day: "2026-12-03" })), "Test day · Thu 3 Dec");
  assert.equal(jobTitle(job({ kind: "test_day", day: null })), "Test day");
  assert.equal(jobTitle(job({ kind: "run", day: null })), "Questions from the training run");
  assert.equal(jobTitle(job({ kind: "compare", day: null })), "Comparison frames");
});

test("a row's facts: the frames; boxes only where something is kept or closes by itself", () => {
  assert.equal(jobFacts(job({ frames: 19, boxes: 261 })), "19 frames");
  assert.equal(jobFacts(job({ frames: 1 })), "1 frame");
  assert.equal(
    jobFacts(job({ frames: 31, boxes: 402, kept: 364, closed: 12 })),
    "31 frames · 402 boxes · 364 kept · 12 with nothing new will close by themselves"
  );
  assert.equal(jobFacts(job({ frames: 2, boxes: 3940, closed: 1 })), "2 frames · 3,940 boxes · 1 with nothing new will close by itself");
});

test("a row's cost: minutes up to 89, half hours from 90", () => {
  assert.equal(jobCost(job({ asks: 261, minutes: 53 })), "261 answers, about 53 min");
  assert.equal(jobCost(job({ asks: 38, about: true, minutes: 8 })), "about 38 answers, about 8 min");
  assert.equal(jobCost(job({ asks: 1, minutes: 1 })), "1 answer, about 1 min");
  assert.equal(jobCost(job({ asks: 445, minutes: 89 })), "445 answers, about 89 min");
  assert.equal(jobCost(job({ asks: 456, minutes: 92 })), "456 answers, about 1.5 h");
  assert.equal(jobCost(job({ asks: 450, minutes: 90 })), "450 answers, about 1.5 h");
  assert.equal(jobCost(job({ asks: 600, minutes: 120 })), "600 answers, about 2 h");
});

test("15 days: the newest 3 are shown, 12 are folded", () => {
  const { shown, folded } = foldDays(days(15));
  assert.deepEqual(shown.map((j) => j.day), ["2026-12-18", "2026-12-17", "2026-12-16"]);
  assert.equal(folded.length, 12);
  assert.equal(foldText(folded), "12 older days, back to Fri 4 Dec");
});

test("a single older day is not folded", () => {
  assert.equal(foldDays(days(4)).shown.length, 4);
  assert.equal(foldDays(days(4)).folded.length, 0);
  assert.equal(foldDays(days(5)).folded.length, 2);
  assert.deepEqual(foldDays([]), { shown: [], folded: [] });
});

test("only shelf days fold; the other jobs stay, in the server's order", () => {
  const jobs = [job({ kind: "run", day: null }), job({ kind: "compare", day: null }), job({ kind: "test_day", day: "2026-12-01" }), ...days(6)];
  const { shown, folded } = foldDays(jobs);
  assert.deepEqual(shown.map((j) => j.kind), ["run", "compare", "test_day", "shelf", "shelf", "shelf"]);
  assert.equal(folded.length, 3);
});

test("a check sheet on its own is one frame like any other", () => {
  // the backend of today gives it a day of its own; the newer one leaves it out, and then nothing waits
  const sheet = job({ day: "2026-12-23", frames: 1, asks: 14, minutes: 3 });
  assert.equal(headText([sheet], NOW), "1 frame to label, newest from Wed 23 Dec (today)");
  assert.deepEqual(foldDays([sheet]), { shown: [sheet], folded: [] });
});

test("what the answers did, with the training loop off", () => {
  const off = { ...DID, min_clean_labels: null, clean_new: null, checks: { same: 0, asked: 0 } };
  assert.deepEqual(didText({ ...off, frames: 0, scored: 0 }), ["You have labelled no frame in the last 7 days."]);
  assert.deepEqual(didText({ ...off, frames: 30, scored: 12 }), [
    "You labelled 30 frames in the last 7 days: 12 count in the accuracy on Model, 18 are for training or for comparing versions. Training is switched off.",
  ]);
  assert.deepEqual(didText({ ...off, frames: 2, scored: 1 }), [
    "You labelled 2 frames in the last 7 days: 1 counts in the accuracy on Model, 1 is for training or for comparing versions. Training is switched off.",
  ]);
  assert.deepEqual(didText({ ...off, frames: 1, scored: 1 }), ["You labelled 1 frame in the last 7 days: 1 counts in the accuracy on Model."]);
  assert.deepEqual(didText({ ...off, frames: 3, scored: 0 }), [
    "You labelled 3 frames in the last 7 days: 3 are for training or for comparing versions. Training is switched off.",
  ]);
  // the live backend does not send `scored`: only how many
  assert.deepEqual(didText({ ...off, frames: 30 }), ["You labelled 30 frames in the last 7 days."]);
});

test("what the answers did, with the loop on or answers kept: a second sentence", () => {
  assert.deepEqual(didText({ ...DID, frames: 30, scored: 12, checks: { same: 0, asked: 0 } }), [
    "You labelled 30 frames in the last 7 days: 12 count in the accuracy on Model, 18 are for training or for comparing versions.",
    "212 of 300 flavour answers towards starting the next training run early.",
  ]);
  assert.deepEqual(didText({ ...DID, frames: 30, min_clean_labels: null, clean_new: null })[1], "27 of 29 checks gave the same answer as before.");
  assert.equal(didText({ ...DID, frames: 30 }).length, 2); // never more than two
  assert.equal(didText({ ...DID, frames: 0 }).length, 1);
});

test("a job starts only from the list just read, on a computer screen, with no studio open", () => {
  const ready = { reading: false, failed: false, open: false, narrow: false };
  assert.equal(mayStart(ready), true);
  assert.equal(mayStart({ ...ready, reading: true }), false); // the studio just closed: some rows are done
  assert.equal(mayStart({ ...ready, failed: true }), false); // the new read failed: the rows shown are the old ones
  assert.equal(mayStart({ ...ready, open: true }), false);
  assert.equal(mayStart({ ...ready, narrow: true }), false); // a phone: labelling needs a computer screen
});
