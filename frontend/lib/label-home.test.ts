// Unit tests for the Label page's words and numbers (run: npm test). Expected values are worked out by hand.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiLabelDid, ApiLabelJob } from "./api-types.ts";
import {
  dayLabel,
  dueText,
  eachText,
  farText,
  firstText,
  framesTitle,
  halfText,
  jobRun,
  jobTitle,
  kindSentence,
  mayStart,
  mineText,
  nextJob,
  pageEnterStarts,
  topCard,
  towardsText,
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

test("a run goes on to the next job after a finished one, until something else is asked for", () => {
  const jobs = [{ audit_ids: ["AUD-1"] }, { audit_ids: ["AUD-2"] }];
  const run = jobRun();
  run.start(["AUD-1"]);
  assert.equal(run.next(jobs), null); // the studio is still open: nothing is asked for
  run.closed(true);
  assert.deepEqual(run.next(jobs), ["AUD-2"]);
  assert.equal(run.next(jobs), null); // one read of the list opens one job
  run.closed(true);
  assert.equal(run.next(jobs), null); // both were opened in this run
  run.start(["AUD-1"]); // a new run: what the last one opened does not count
  run.closed(true);
  assert.deepEqual(run.next(jobs), ["AUD-2"]);
  run.start(["AUD-1"]);
  run.closed(false); // closed before its last frame
  assert.equal(run.next(jobs), null);
  run.start(["AUD-1"]);
  run.closed(true);
  run.stop(); // the window of the alerts opened while the list was read again
  assert.equal(run.next(jobs), null);
});

test("the frames card is named by how many frames wait", () => {
  assert.equal(framesTitle(0), "Frames to label");
  assert.equal(framesTitle(1), "1 frame to label");
  assert.equal(framesTitle(411), "411 frames to label");
  assert.equal(framesTitle(3184), "3,184 frames to label");
});

test("what one frame takes comes from the first job, and is at least a minute", () => {
  assert.equal(eachText(job({ frames: 19, minutes: 53 })), "About 3 min each. Stop any time: saved frames stay saved.");
  assert.equal(eachText(job({ frames: 6, minutes: 8 })), "About 1 min each. Stop any time: saved frames stay saved.");
  assert.equal(eachText(job({ frames: 9, minutes: 2 })), "About 1 min each. Stop any time: saved frames stay saved.");
});

test("about half of the day frames are for training, true to the training loop", () => {
  assert.equal(halfText([job({})], false), "About half are saved to teach the next model; training is off now.");
  assert.equal(halfText([job({ kind: "run", day: null }), job({})], true), "About half teach the next model.");
  // the other kinds of work are not split in two
  assert.equal(halfText([job({ kind: "run", day: null }), job({ kind: "compare", day: null })], false), null);
  assert.equal(halfText([], true), null);
});

test("work that is no plain day is named before Start", () => {
  assert.equal(firstText(job({ day: "2026-12-18" })), null);
  assert.equal(firstText(job({ kind: "run", day: null })), "First: Questions from the training run");
  assert.equal(firstText(job({ kind: "compare", day: null })), "First: Comparison frames");
  assert.equal(firstText(job({ kind: "test_day", day: "2026-12-03" })), "First: Test day · Thu 3 Dec");
});

test("without a photo to stand above its name, a day is named before Start too", () => {
  assert.equal(firstText(job({ day: "2026-12-18" }), false), "First: Fri 18 Dec");
  assert.equal(firstText(job({ kind: "compare", day: null }), false), "First: Comparison frames");
});

test("the person's own count, only when there is one", () => {
  assert.equal(mineText({ ...DID, frames: 0 }), null);
  assert.equal(mineText({ ...DID, frames: 31 }), "You labelled 31 frames in the last 7 days.");
  assert.equal(mineText({ ...DID, frames: 1 }), "You labelled 1 frame in the last 7 days.");
});

test("how far the next training run is, only while the loop is on", () => {
  assert.equal(towardsText({ ...DID, clean_new: 57, min_clean_labels: 200 }), "57 of 200 flavour answers towards the next training run.");
  assert.equal(towardsText({ ...DID, clean_new: null, min_clean_labels: null }), null);
  assert.equal(towardsText({ ...DID, clean_new: null }), null);
});

test("the training loop is on when it sends the number of labels it waits for", () => {
  assert.equal(trainingOn({ ...DID, min_clean_labels: 300 }), true);
  assert.equal(trainingOn({ ...DID, min_clean_labels: 0 }), true);
  assert.equal(trainingOn({ ...DID, min_clean_labels: null }), false);
});

test("each kind of job says what it does, true to the training loop", () => {
  for (const on of [true, false]) {
    assert.equal(kindSentence("shelf", on), "Name the products in each photo. Your answers are compared with the camera's to see how accurate it is.");
  }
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

test("a job starts only from the list just read, on a computer screen, with no window open", () => {
  const ready = { reading: false, failed: false, open: false, alerts: false, narrow: false };
  assert.equal(mayStart(ready), true);
  assert.equal(mayStart({ ...ready, reading: true }), false); // the studio just closed: some rows are done
  assert.equal(mayStart({ ...ready, failed: true }), false); // the new read failed: the rows shown are the old ones
  assert.equal(mayStart({ ...ready, open: true }), false);
  assert.equal(mayStart({ ...ready, alerts: true }), false); // the window of the alerts: Enter is not for the page
  assert.equal(mayStart({ ...ready, narrow: true }), false); // a phone: labelling needs a computer screen
});

test("which card stands on top is said once, when the page knows it and what it looks like", () => {
  const read = { frames: null, listFailed: false, alertsKnown: false, shown: false };
  assert.equal(topCard(read), null); // the list is on its way: one grey card
  // frames wait: they are on top whatever the alerts turn out to be, which load in their place below
  assert.equal(topCard({ ...read, frames: 411 }), "frames");
  // none wait: the alerts go on top, and their card can look three ways, so it is waited for
  assert.equal(topCard({ ...read, frames: 0 }), null);
  assert.equal(topCard({ ...read, frames: 0, alertsKnown: true }), "alerts");
  // the list did not come: the frames card says so on top
  assert.equal(topCard({ ...read, listFailed: true }), "frames");
  // a list read before stays in charge when it could not be read again
  assert.equal(topCard({ ...read, frames: 0, listFailed: true, alertsKnown: true }), "alerts");
});

test("cards that were shown do not give way to the grey one again", () => {
  // the alerts are asked for again after a failure: they load in their card
  assert.equal(topCard({ frames: 0, listFailed: false, alertsKnown: false, shown: true }), "alerts");
});
