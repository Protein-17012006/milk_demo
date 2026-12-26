import assert from "node:assert/strict";
import { test } from "node:test";
import {
  allVersionRows,
  beforeText,
  buttonsView,
  candidateView,
  confirmQuestion,
  liveWords,
  pollDelay,
  quietText,
  reasonWords,
  requestStatus,
  runnerQuiet,
  sinceText,
  statusText,
  stoppedWords,
  verdictText,
  versionLabelsText,
  askFor,
  requestError,
  requestUnseen,
  switchedAt,
} from "./model-versions.ts";
import type { ApiModelCandidate, ApiModelScore, ApiModelVersionItem, ApiVerdict, ApiVersionBefore, ApiVersionsState } from "./api-types.ts";

const verdict = (state: ApiVerdict["state"], missing: string[] = []): ApiVerdict => ({ state, missing, p: 0.01, sku_drops: [] });

const score = (over: Partial<ApiModelScore> = {}): ApiModelScore => ({
  right: 8, missed: 1, wrong_name: 1, of: 10, per_100: [80, 10, 10], of_100: [80, 10, 10], likely_by_day: [0.7, 0.9],
  too_hidden_to_name: 0, photos_with_goods: 40, photos: 40, days: 8, from: "2026-12-10", to: "2026-12-18",
  labelled_by: { agent: 40 }, people: 0, newest_labelled_photo: "2026-12-18", state: "full", ...over,
});

const before = (over: Partial<ApiVersionBefore> = {}): ApiVersionBefore => ({
  ...score({ of_100: [54, 42, 4], likely_by_day: [0.387, 0.651], from: "2026-12-04", to: "2026-12-09" }),
  version: "v1", live_from: "2026-11-26T15:30:00+07:00", comparable: true, ...over,
});

const candidate = (over: Partial<ApiModelCandidate> = {}): ApiModelCandidate => ({
  version: "v3", now_status: "running", running_since: "2026-12-08T18:38:00+07:00", stopped_reason: null, decided_at: null,
  shelf_in_view: { photos: 7, live_boxes: 30, candidate_boxes: 50 }, empty_table: { photos: 9, live_boxes: 25, candidate_boxes: 8 }, unclear: null,
  labelled_photos: 2, units: 44, live_right: 11, candidate_right: 23,
  verdict: verdict("waiting", ["2 more days", "28 more judged frames"]), criteria: null, ...over,
});

const item = (version_id: string, over: Partial<ApiModelVersionItem> = {}): ApiModelVersionItem => ({
  camera_id: "CAM", version_id, status: "replaced", ...over,
});

const page = (over: object = {}) => ({
  live_version: "v2" as string | null,
  live_since: "2026-12-10T11:40:00+07:00",
  score: score(),
  version_before: before() as ApiVersionBefore | null,
  candidate: null as ApiModelCandidate | null,
  sku_names: {},
  versions: {
    state: { live: "v2", previous: "v1", training: { enabled: false } } as ApiVersionsState,
    items: [item("v2", { status: "live", live_from: "2026-12-10T11:40:00+07:00", what_changed: "Reads one more product." })],
    actions: { put_live: "No.", discard: "No.", rollback: null as string | null },
  },
  ...over,
});

test("a waiting verdict lists what is missing, in photos", () => {
  assert.equal(
    verdictText(verdict("waiting", ["1 more day", "18 more judged frames"])),
    "Needs 1 more day and 18 more judged photos before a decision."
  );
});

test("the three decided verdicts read plainly, and a worse one names the products", () => {
  assert.equal(verdictText(verdict("better")), "Better than the live version");
  assert.equal(verdictText(verdict("no_difference")), "No difference seen");
  assert.equal(verdictText(verdict("worse")), "Worse than the live version");
  assert.equal(
    verdictText({ state: "worse", missing: [], p: 0.5, sku_drops: ["o"] }, { o: "Slide Original 145g" }),
    "Worse than the live version: Slide Original 145g fell more than 5 points behind"
  );
});

test("the live version says what changed only when the row says it, and whether training is off", () => {
  assert.equal(liveWords(page()).changed, "Reads one more product.");
  assert.equal(liveWords(page()).waiting, "No new version is waiting. Training is off.");
  const bare = page({ versions: { ...page().versions, items: [item("v2")], state: { live: "v2" } } });
  assert.equal(liveWords(bare).changed, null);
  assert.equal(liveWords(bare).waiting, "No new version is waiting.");
  assert.equal(liveWords(page({ candidate: candidate() })).waiting, null);
});

test("the version before stands with its days and range, and says the shelf was another", () => {
  assert.equal(
    beforeText(page()),
    "Version before: 54 right, 42 missed, 4 called something else, on 4–9 Dec (likely 39 to 65). " +
      "Other days and another shelf: part of the gap is the shelf."
  );
  assert.equal(
    beforeText(page({ version_before: before({ likely_by_day: null }) })),
    "Version before: 54 right, 42 missed, 4 called something else, on 4–9 Dec. Other days and another shelf: part of the gap is the shelf."
  );
});

test("two scores that cannot be compared are not set side by side", () => {
  assert.equal(
    beforeText(page({ version_before: before({ comparable: false }) })),
    "Cannot compare yet: the two were labelled in different ways."
  );
});

test("without a score of the live version the first card speaks of the one before, so this block does not", () => {
  assert.equal(beforeText(page({ score: score({ state: "none" }) })), null);
  assert.equal(beforeText(page({ score: null })), null);
  assert.equal(beforeText(page({ version_before: null })), null);
  assert.equal(beforeText(page({ version_before: before({ state: "none" }) })), null);
});

test("an admin's buttons: roll back alone, or all three beside a candidate, each off with the API's sentence", () => {
  const alone = buttonsView(page(), false);
  assert.deepEqual(alone.buttons, [{ action: "rollback", words: "Roll back", off: false, why: null }]);
  assert.deepEqual(alone.reasons, []);

  const withNew = buttonsView(page({ candidate: candidate() }), false);
  assert.deepEqual(withNew.buttons.map((b) => [b.action, b.off]), [["put_live", true], ["discard", true], ["rollback", false]]);
  assert.deepEqual(withNew.reasons, ["Put live: No.", "Discard: No."]);
  // a candidate that stopped can be neither put live nor discarded
  assert.equal(buttonsView(page({ candidate: candidate({ now_status: "stopped" }) }), false).buttons.length, 1);
});

test("one reason for every button is said once, and a request in hand turns them all off", () => {
  const off = "Off while the counting machine is off.";
  const locked = page({ candidate: candidate(), versions: { ...page().versions, actions: { put_live: off, discard: off, rollback: off } } });
  assert.deepEqual(buttonsView(locked, false).reasons, [off]);
  const busy = buttonsView(page(), true);
  assert.equal(busy.buttons[0].off, true);
});

test("a confirm step says when counting restarts and when the parallel run ends", () => {
  const restart = "The counting worker restarts; counting pauses for about a minute.";
  const running = { now_status: "running" as const };
  const waiting = { now_status: "waiting" as const };
  assert.equal(confirmQuestion("put_live", running), `Put the new version live? ${restart}`);
  assert.equal(
    confirmQuestion("discard", running),
    `Discard the new version? It stops running in parallel; the live version is not touched. ${restart}`
  );
  assert.equal(confirmQuestion("discard", waiting), "Discard the new version? The live version is not touched.");
  assert.equal(confirmQuestion("rollback", null), `Roll back to the version before? ${restart}`);
  assert.equal(confirmQuestion("rollback", running), `Roll back to the version before? The parallel run of the new version ends too. ${restart}`);
  // which one comes back: after a roll back a moment ago, by this person or another, it is the one just left
  const until = "2026-12-26T11:02:09+07:00";
  assert.equal(confirmQuestion("rollback", null, { until, changed: false }), `Roll back to the version that was live until 11:02, 26 Dec? ${restart}`);
  assert.equal(
    confirmQuestion("rollback", running, { until: null, changed: true }),
    `Roll back to the version before? The live version has changed since you last asked. The parallel run of the new version ends too. ${restart}`
  );
  assert.equal(confirmQuestion("put_live", running, "2026-12-26T11:02:09+07:00"), `Put the new version live? ${restart}`);
});

test("the candidate's table has both ways, the shelf and the empty table", () => {
  const view = candidateView(candidate(), {});
  assert.equal(view.heading, "The new version, running since 18:38, 8 Dec, on the same photos");
  assert.deepEqual(view.rows, [
    { label: "Shelf in the photo, 7 photos", live: "30 boxes", next: "50 boxes" },
    { label: "No shelf in the photo, 9 photos (right is about 0)", live: "25 boxes", next: "8 boxes" },
    { label: "2 labelled photos, 44 units", live: "11 right", next: "23 right" },
  ]);
  // photos where nobody can say whether the shelf is there stand apart: their boxes are neither right nor wrong
  const weak = candidateView(candidate({ unclear: { photos: 81, live_boxes: 74, candidate_boxes: 224 } }), {});
  assert.deepEqual(weak.rows[2], { label: "Not clear if the shelf is in the photo, 81 photos", live: "74 boxes", next: "224 boxes" });
  assert.equal(weak.rows.length, 4);
  assert.equal(view.note, "More boxes is not better by itself. Needs 2 more days and 28 more judged photos before a decision.");
  assert.equal(view.verdict, null);
  assert.equal(view.stopped, null);
});

test("what the API does not know is said, never drawn as 0", () => {
  const view = candidateView(candidate({ shelf_in_view: null, empty_table: null, labelled_photos: 0, units: 0, live_right: 0, candidate_right: 0 }), {});
  assert.deepEqual(view.rows, [
    { label: "Shelf in the photo", live: "not known yet", next: "not known yet" },
    { label: "No shelf in the photo", live: "not known yet", next: "not known yet" },
    { label: "Labelled photos", live: "none yet", next: "none yet" },
  ]);
  const ended = candidateView(candidate({ now_status: "stopped", shelf_in_view: null }), {});
  assert.equal(ended.rows?.[0].live, "not recorded");
});

test("a decided verdict is its own line", () => {
  const view = candidateView(candidate({ verdict: verdict("better") }), {});
  assert.equal(view.verdict, "Better than the live version");
  assert.equal(view.note, "More boxes is not better by itself.");
});

test("a stopped candidate keeps its table and says why in plain words", () => {
  const view = candidateView(
    candidate({ now_status: "stopped", stopped_reason: "night boxes: 17.5 more per 100 frames than the live version", decided_at: "2026-12-08T22:40:00+07:00" }),
    {}
  );
  assert.equal(view.heading, "The new version, stopped, on the same photos");
  assert.equal(view.rows?.length, 3);
  assert.equal(view.note, "More boxes is not better by itself.");
  assert.equal(
    view.stopped,
    "Stopped automatically at 22:40, 8 Dec: on some photos of the empty table it drew more boxes than the live version. " +
      "Over all photos without the shelf it drew fewer, 8 against 25."
  );
});

test("each reason for a stop has its words; what is not recorded is not made up", () => {
  const stopped = (stopped_reason: string | null, over: Partial<ApiModelCandidate> = {}) =>
    stoppedWords(candidate({ now_status: "stopped", stopped_reason, empty_table: null, ...over }));
  assert.equal(
    stopped("night boxes: 2 more per 100 frames than the live version"),
    "Stopped automatically: on some photos of the empty table it drew more boxes than the live version. When it stopped was not recorded."
  );
  assert.equal(stopped("too_slow", { decided_at: "2026-12-08T22:40:00+07:00" }), "Stopped automatically at 22:40, 8 Dec: it took too long to read a photo.");
  assert.equal(
    stopped("label-free check: two names for one unit", { decided_at: "2026-12-08T22:40:00+07:00" }),
    "Stopped automatically at 22:40, 8 Dec: it failed a check that needs no labels."
  );
  assert.equal(stopped("taken out when v4 went live", { decided_at: "2026-12-08T22:40:00+07:00" }), "Stopped at 22:40, 8 Dec: another version went live.");
  assert.equal(stopped("worker restarts", { decided_at: "2026-12-08T22:40:00+07:00" }), "Stopped automatically at 22:40, 8 Dec: the counting worker kept restarting.");
  assert.equal(stopped("no weights in v4/slide.pt", { decided_at: "2026-12-08T22:40:00+07:00" }), "Stopped at 22:40, 8 Dec.");
  assert.equal(stopped("no weights in v4/slide.pt"), "Stopped. When it stopped was not recorded.");
  assert.equal(stopped(null, { decided_at: "2026-12-08T22:40:00+07:00" }), "Ended at 22:40, 8 Dec.");
  assert.equal(stopped(null), "Why it stopped was not recorded.");
});

test("all versions: each with its name, date, status, score and labelled photos", () => {
  const items = [
    item("train-1", { status: "stopped", stopped_reason: "Training train-1: gate 1: reuse_right 0.9 < 0.99", created_at: "2026-12-13T10:00:00+07:00" }),
    item("v2", { status: "live", live_from: "2026-12-10T11:40:00+07:00", label_frames: 60, labellers: 3 }),
    item("v1", { created_at: "2026-11-26T10:00:00+07:00" }),
  ];
  const rows = allVersionRows(page({ versions: { ...page().versions, items } }));
  assert.deepEqual(rows, [
    { id: "train-1", name: "train-1", raw: true, about: "Made 13 Dec. Stopped: the automatic labels did not pass their check.", score: null, labels: "Labels not recorded." },
    { id: "v2", name: "Live version", raw: false, about: "Live since 10 Dec.", score: "80 right, 10 missed, 10 called something else, on 10–18 Dec.", labels: "Trained with 60 labelled photos from 3 people." },
    { id: "v1", name: "Version before", raw: false, about: "Live from 26 Nov. Replaced.", score: "54 right, 42 missed, 4 called something else, on 4–9 Dec.", labels: "Labels not recorded." },
  ]);
});

test("all versions keeps two scores apart when they cannot be compared, and says when there is none", () => {
  const items = [item("v2", { status: "live" }), item("v1")];
  const apart = allVersionRows(page({ versions: { ...page().versions, items }, version_before: before({ comparable: false }) }));
  assert.equal(apart[1].score, "Cannot compare yet: the two were labelled in different ways.");
  const none = allVersionRows(page({
    versions: { ...page().versions, items },
    score: score({ state: "none", photos_with_goods: 7, newest_labelled_photo: "2026-12-04" }),
    version_before: before({ comparable: false }),
  }));
  assert.equal(none[0].score, "No score yet: 7 of 30 photos count so far, the newest labelled one from 4 Dec.");
  assert.equal(none[1].score, "54 right, 42 missed, 4 called something else, on 4–9 Dec.");
});

test("every status has its words", () => {
  assert.equal(statusText("parallel"), "Running in parallel");
  assert.equal(statusText("stopped", "too_slow"), "Stopped: too_slow");
  assert.equal(statusText("stopped"), "Stopped");
  assert.equal(statusText("candidate"), "Waiting to start");
  assert.equal(statusText("something new"), "something new");
});

test("a time reads as every page writes it, on the store's clock", () => {
  const now = new Date("2026-11-29T02:00:00Z"); // 09:00 on 29/11 in UTC+7
  assert.equal(sinceText("2026-11-28T09:05:00+07:00", now), "09:05, 28 Nov");
  assert.equal(sinceText("2026-11-29T01:05:00Z", now), "08:05");
  assert.equal(sinceText(undefined, now), "—");
});

test("a request waits until the counting machine has answered that very request", () => {
  const request = { id: "r2", action: "put_live" as const, version_id: "v2", by: "a@b.c", at: "2026-11-28T09:00:00+07:00" };
  const idle: ApiVersionsState = { live: "v1" };
  assert.deepEqual(requestStatus(idle), { kind: "idle" });
  assert.deepEqual(requestStatus({ ...idle, request }), { kind: "waiting" });
  const earlier = { request_id: "r1", ok: true, message: "", at: "2026-11-27T09:00:00+07:00" };
  assert.deepEqual(requestStatus({ ...idle, request, last_result: earlier }), { kind: "waiting" });
  const done = { request_id: "r2", ok: true, message: "", at: "2026-11-28T09:01:00+07:00" };
  assert.deepEqual(requestStatus({ ...idle, request, last_result: done }), { kind: "idle" });
  const failed = { ...done, ok: false, message: "The worker did not start with v2." };
  assert.deepEqual(requestStatus({ ...idle, request, last_result: failed }), { kind: "failed", message: "The worker did not start with v2." });
});

test("the counting machine counts as quiet when it has not been seen for three minutes", () => {
  const now = Date.parse("2026-11-28T09:10:00+07:00");
  assert.equal(runnerQuiet("2026-11-28T09:08:30+07:00", now), false);
  assert.equal(runnerQuiet("2026-11-28T09:06:59+07:00", now), true);
  assert.equal(runnerQuiet(undefined, now), true);
  assert.equal(runnerQuiet("not a time", now), true);
});

test("silence of the counting machine is said only while something can still be asked of it", () => {
  const now = new Date("2026-12-12T09:00:00+07:00");
  const state = { live: "v2", runner_seen_at: "2026-12-12T08:00:00+07:00" };
  assert.match(quietText(state, { put_live: "x", discard: "x", rollback: null }, false, now) ?? "", /has not answered since 08:00/);
  assert.equal(quietText(state, { put_live: "x", discard: "x", rollback: "x" }, false, now), null);
  assert.match(quietText(state, { put_live: "x", discard: "x", rollback: "x" }, true, now) ?? "", /A request waits/);
  assert.equal(quietText({ ...state, runner_seen_at: "2026-12-12T08:59:00+07:00" }, { put_live: null, discard: null, rollback: null }, true, now), null);
});

test("the block looks again quickly only while a live machine is working on a fresh request", () => {
  assert.equal(pollDelay({ waiting: true, quiet: false, waitedMs: 20_000 }), 5_000);
  assert.equal(pollDelay({ waiting: true, quiet: true, waitedMs: 20_000 }), 60_000);
  assert.equal(pollDelay({ waiting: true, quiet: false, waitedMs: 3 * 60_000 }), 60_000);
  assert.equal(pollDelay({ waiting: false, quiet: false, waitedMs: 0 }), 60_000);
});

test("a version says whether people's labels are in it", () => {
  assert.equal(versionLabelsText({}), "Labels not recorded.");
  assert.equal(versionLabelsText({ label_frames: 0 }), "No people's labels in this version.");
  assert.equal(versionLabelsText({ label_frames: 60, labellers: 3 }), "Trained with 60 labelled photos from 3 people.");
  assert.equal(versionLabelsText({ label_frames: 1, labellers: 1 }), "Trained with 1 labelled photo from 1 person.");
  assert.equal(versionLabelsText({ label_frames: 60 }), "Trained with 60 labelled photos.");
});

test("a reason the counting machine wrote as a code is said in plain words in the list", () => {
  assert.equal(
    reasonWords("night boxes: 17.5 more per 100 frames than the live version"),
    "on some photos of the empty table it drew more boxes than the live version",
  );
  assert.equal(reasonWords("night boxes: 10.0917 per 100 frames"), "it drew boxes on the empty table at night");
  assert.equal(reasonWords("too_slow"), "it took too long to read a photo");
  assert.equal(reasonWords("error: RuntimeError"), "it hit an error");
  assert.equal(reasonWords("worker restarts"), "the counting worker kept restarting");
  assert.equal(reasonWords("the worker did not start with it"), "the counting worker did not start with it");
  assert.equal(reasonWords("label-free check: X"), "it failed a check that needs no labels");
  assert.equal(reasonWords("taken out when v4 went live"), "another version went live");
  assert.equal(reasonWords("Training train-1: gate 1: reuse_right 0.9 < 0.99"), "the automatic labels did not pass their check");
  assert.equal(reasonWords("Training train-1 stopped at train: CUDA out of memory"), "its training did not finish");
  assert.equal(reasonWords("Training train-1: no usable day"), "its training did not finish");
  assert.equal(reasonWords("gate 1: no."), undefined); // not a form the machine writes: the page says no more than it knows
  assert.equal(reasonWords(undefined), undefined);
});

test("the list says why a version stopped without codes, run names or people", () => {
  const about = (over: Partial<ApiModelVersionItem>) =>
    allVersionRows(page({ versions: { ...page().versions, items: [item("train-1", { status: "stopped", created_at: "2026-12-02T15:04:00+07:00", ...over })] } }))[0].about;
  assert.equal(about({ stopped_reason: "Training train-1 stopped at stopped by hand: replaced by another run (someone 30/11)" }), "Made 2 Dec. Stopped by hand.");
  const quick_numbers = { first: true, flavour: { live: 0.8, new: 0.9 }, found: { live: 0.8, new: 0.9 }, notes: [], s2_known: 40 };
  assert.equal(about({ stopped_reason: "Training train-1: extras 0.4 per frame, needs at most 0.3", quick_numbers }), "Made 2 Dec. Stopped: the new model did not pass its test.");
  assert.equal(about({ stopped_reason: "Training train-1: extras 0.4 per frame, needs at most 0.3" }), "Made 2 Dec. Stopped: its training did not finish.");
  assert.equal(about({ stopped_reason: "KeyError: 'weights'" }), "Made 2 Dec. Stopped.");
  assert.equal(about({}), "Made 2 Dec. Stopped.");
});

test("no new version is said to wait only when none waits in the list either", () => {
  for (const status of ["candidate", "parallel"]) {
    const p = page();
    p.versions.items = [...p.versions.items, item("v9", { status })];
    assert.equal(liveWords(p).waiting, null, status);
  }
});

test("after a roll back the live version's date is that of the switch, not of its first time", () => {
  const p = { ...page(), live_since: "2026-12-20T09:00:00+07:00" };
  assert.match(allVersionRows(p).find((row) => row.id === p.live_version)!.about, /^Live since 20 Dec\./);
});

test("an answer that never came is not said to be a request that was not sent", () => {
  const lost = { text: "No answer came back. The request may have been sent: look before you try again.", sure: false, stays: false };
  assert.deepEqual(requestError(new TypeError("Failed to fetch"), "discard"), lost);
  const failed = Object.assign(new Error("Gateway"), { name: "ApiError", status: 504, code: "HTTP_504" });
  assert.deepEqual(requestError(failed, "discard"), lost);
});

test("a no of the server is quoted, with what it was said to", () => {
  const no = Object.assign(new Error("Another request is still running."), { name: "ApiError", status: 409, code: "NOT_ALLOWED" });
  assert.deepEqual(requestError(no, "discard"), { text: 'Discard was refused: "Another request is still running."', sure: true, stays: false });
  assert.equal(requestError(no, "rollback").text, 'Roll back was refused: "Another request is still running."');
  const bare = Object.assign(new Error("HTTP 429"), { name: "ApiError", status: 429, code: "HTTP_429" });
  assert.deepEqual(requestError(bare, "put_live"), { text: "Put live could not be sent.", sure: true, stays: false });
  // the page is read again at once and shows the other version: without this line a second press would look like a first
  const changed = Object.assign(new Error("The live version had changed before this was asked."), { name: "ApiError", status: 409, code: "LIVE_CHANGED" });
  assert.deepEqual(requestError(changed, "rollback"), { text: 'Roll back was refused: "The live version had changed before this was asked."', sure: true, stays: true });
});

test("when the last switch was is known from the counting machine's own answer, else not said", () => {
  const request = { id: "r2", action: "rollback" as const, by: "a@b.c", at: "2026-12-26T11:01:00+07:00" };
  const last_result = { request_id: "r2", ok: true, message: "", at: "2026-12-26T11:02:09+07:00" };
  assert.equal(switchedAt({ request, last_result }), "2026-12-26T11:02:09+07:00");
  assert.equal(switchedAt({ request: { ...request, action: "put_live" }, last_result }), "2026-12-26T11:02:09+07:00");
  // the hour of the page's "since" can be an hour off, or the day the version was made
  assert.equal(switchedAt({ request: { ...request, action: "discard" }, last_result }), null);
  assert.equal(switchedAt({ request, last_result: { ...last_result, ok: false } }), null);
  assert.equal(switchedAt({ request: { ...request, id: "r3" }, last_result }), null);
  assert.equal(switchedAt({}), null);
});

test("a request is the one of the page its button was pressed on", () => {
  const p = { ...page(), camera_id: "CAM-1", candidate: candidate({ version: "v3" }) };
  p.versions.state = { live: "v2", previous: "v1" };
  assert.deepEqual(askFor("rollback", p, null).body, { camera_id: "CAM-1", action: "rollback", version_id: "v1" });
  assert.deepEqual(askFor("discard", p, null).body, { camera_id: "CAM-1", action: "discard", version_id: "v3" });
  assert.deepEqual(askFor("put_live", p, null).body, { camera_id: "CAM-1", action: "put_live", version_id: "v3" });
  assert.equal(askFor("rollback", p, null).live, p.live_version);
  // asked before, from a page with another live version: refused, lost or done, it is said before the next one goes out
  assert.match(askFor("rollback", p, "v0").question, /has changed since you last asked/);
  assert.doesNotMatch(askFor("rollback", p, p.live_version).question, /has changed/);
  assert.doesNotMatch(askFor("rollback", p, null).question, /has changed/);
});

test("a request the server took is waited for until the page shows it", () => {
  const sent = { id: "r2", action: "discard" as const, version_id: "v2", by: "a@b.c", at: "2026-11-28T09:00:00+07:00" };
  assert.equal(requestUnseen(null, {}, "2026-11-28T09:00:01+07:00"), false);
  // the page was read before it, then a moment too early to show it
  assert.equal(requestUnseen(sent, {}, "2026-11-28T08:56:00+07:00"), true);
  assert.equal(requestUnseen(sent, { request: { ...sent, id: "r1" } }, "2026-11-28T02:00:01+00:00"), true);
  assert.equal(requestUnseen(sent, { request: sent }, "2026-11-28T09:00:01+07:00"), false);
  // another request took its place: not waited for without end
  assert.equal(requestUnseen(sent, { request: { ...sent, id: "r3" } }, "2026-11-28T09:01:00+07:00"), false);
});
