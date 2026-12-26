// What the Model page says about its versions (spec 2026-12-25-model-page-design, 3.6 and 3.7): the live one beside the
// one before, the new one's table, Put live, Discard and Roll back, the request in hand, and every version in one list.
// The backend decides what may be asked (model_versions.can); these only say what to show.
// Imports are relative so Node can run the unit tests without the Next.js path aliases.
import type {
  ApiModelCandidate,
  ApiModelScore,
  ApiModelVersionItem,
  ApiVerdict,
  ApiVersionBefore,
  ApiVersionRequest,
  ApiVersionsState,
  VersionAction,
} from "./api-types";
import { count } from "./format.ts";
import { refusedText } from "./model-ui.ts";
import { dateRange, noScoreText, versionName, type SkuNames } from "./model-page.ts";
import { dayText, ictDay, timeText } from "./time.ts";

const STATUS: Record<string, string> = {
  candidate: "Waiting to start",
  parallel: "Running in parallel",
  live: "Live",
  replaced: "Replaced",
  discarded: "Discarded",
  stopped: "Stopped",
};

/** A version's status in words; a stopped one says why when the reason is known. */
export function statusText(status: string, reason?: string | null): string {
  if (status === "stopped" && reason) return `Stopped: ${reason}`;
  return STATUS[status] ?? status;
}

/** How the parallel run stands, as one sentence. `names` gives product names for model labels. */
export function verdictText(v: ApiVerdict, names: SkuNames = {}): string {
  if (v.state === "waiting") return `Needs ${v.missing.join(" and ").replace(/frame/g, "photo")} before a decision.`;
  if (v.state === "better") return "Better than the live version";
  if (v.state === "no_difference") return "No difference seen";
  const fell = v.sku_drops.map((sku) => names[sku] ?? sku);
  return fell.length
    ? `Worse than the live version: ${fell.join(", ")} fell more than 5 points behind`
    : "Worse than the live version";
}

const STOPPED_BY_HAND = /^Training \S+ stopped at stopped by hand\b/;

/** What the counting machine and the training loop write when they stop a version (server/milk/candidate.py,
 * ops/decide.py, ops/runner.py, ops/cycle_result.py), and the few words the page says for it. The first match counts. */
const REASONS: [RegExp, string][] = [
  [/^night boxes: .* than the live version$/, "on some photos of the empty table it drew more boxes than the live version"],
  [/^night boxes\b/, "it drew boxes on the empty table at night"],
  [/^too_slow$/, "it took too long to read a photo"],
  [/^error: /, "it hit an error"],
  [/^worker restarts$/, "the counting worker kept restarting"],
  [/^the worker did not start with it$/, "the counting worker did not start with it"],
  [/^label-free check: /, "it failed a check that needs no labels"],
  [/^taken out when .+ went live$/, "another version went live"],
  [/^Training \S+: gate 1: /, "the automatic labels did not pass their check"],
  [/^Training \S+(:| stopped at) /, "its training did not finish"],
];

/** Why a version stopped, without the machine's codes and numbers; undefined for anything it does not write, so that
 * the page says no more than it knows. */
export const reasonWords = (reason: string | null | undefined): string | undefined =>
  reason ? REASONS.find(([form]) => form.test(reason))?.[1] : undefined;

/** A stopped version in the list. One with the numbers of the test beside the live version was trained and fell there. */
function stoppedText({ stopped_reason: reason, quick_numbers: tested }: ApiModelVersionItem): string {
  if (reason && STOPPED_BY_HAND.test(reason)) return "Stopped by hand";
  const training = reason?.startsWith("Training ") && !/^Training \S+: gate 1: /.test(reason);
  return statusText("stopped", training && tested ? "the new model did not pass its test" : reasonWords(reason));
}

// ---- the live version ----------------------------------------------------------------------------------------------

/** What these sentences read of GET /model/page. */
export interface VersionsPage {
  live_version: string | null;
  score: ApiModelScore | null;
  version_before: ApiVersionBefore | null;
  candidate: ApiModelCandidate | null;
  /** When the live version was last switched to. */
  live_since?: string | null;
  versions: {
    state: ApiVersionsState;
    items: ApiModelVersionItem[];
    actions: Record<VersionAction, string | null>;
  };
}

/** What the live version changed, as a person wrote it (nothing when nobody did), and that no new one waits. */
export function liveWords(page: VersionsPage): { changed: string | null; waiting: string | null } {
  const row = page.versions.items.find((v) => v.version_id === page.live_version);
  const off = page.versions.state.training?.enabled === false ? " Training is off." : "";
  const waits = page.candidate !== null || page.versions.items.some((v) => v.status === "candidate" || v.status === "parallel");
  return { changed: row?.what_changed || null, waiting: waits ? null : `No new version is waiting.${off}` };
}

const CANNOT_COMPARE = "Cannot compare yet: the two were labelled in different ways.";

/** "80 right, 17 missed, 3 called something else, on 10–18 Dec"; null when there is no score. */
function scoreWords(score: ApiModelScore, range = false): string | null {
  if (score.state === "none" || !score.of_100 || !score.from || !score.to) return null;
  const [right, missed, wrong] = score.of_100;
  const likely =
    range && score.likely_by_day
      ? ` (likely ${Math.round(score.likely_by_day[0] * 100)} to ${Math.round(score.likely_by_day[1] * 100)})`
      : "";
  return `${right} right, ${missed} missed, ${wrong} called something else, on ${dateRange(score.from, score.to)}${likely}`;
}

const hasScore = (score: ApiModelScore | null): boolean => score !== null && score.state !== "none";

/** The score of the version before, under the live one. Null without a score of the live one: the first card then
 * shows the one before by itself. */
export function beforeText(page: VersionsPage): string | null {
  const before = page.version_before;
  if (!before || !hasScore(page.score)) return null;
  const words = scoreWords(before, true);
  if (!words) return null;
  if (!before.comparable) return CANNOT_COMPARE;
  return `Version before: ${words}. Other days and another shelf: part of the gap is the shelf.`;
}

// ---- the new version -----------------------------------------------------------------------------------------------

const momentText = (iso: string): string => `${iso.slice(11, 16)}, ${dayText(iso)}`;

/** Why a new version no longer runs, in plain words; what the API does not say is said to be unknown. */
export function stoppedWords(candidate: ApiModelCandidate): string {
  const { stopped_reason: reason, decided_at: at, empty_table: table } = candidate;
  const when = at ? ` at ${momentText(at)}` : "";
  if (!reason) return at ? `Ended${when}.` : "Why it stopped was not recorded.";
  const unknown = at ? "" : " When it stopped was not recorded.";
  const auto = (why: string) => `Stopped automatically${when}: ${why}.`;
  if (reason.startsWith("night boxes")) {
    let all = "";
    if (table) {
      const { live_boxes: live, candidate_boxes: next } = table;
      const way = next < live ? "fewer" : next > live ? "more" : "the same number";
      all = ` Over all photos without the shelf it drew ${way}, ${next} against ${live}.`;
    }
    return auto("on some photos of the empty table it drew more boxes than the live version") + all + unknown;
  }
  const why = reasonWords(reason);
  if (why && !reason.startsWith("taken out when ")) return auto(why) + unknown;
  return `Stopped${when}${why ? `: ${why}` : ""}.${unknown}`;
}

export interface CandidateRow {
  label: string;
  live: string;
  next: string;
}

export interface CandidateView {
  heading: string;
  /** The shelf in the photo, the empty table, the labelled photos: the same photos read by both versions. */
  rows: CandidateRow[];
  note: string;
  /** Only once the run has decided. */
  verdict: string | null;
  stopped: string | null;
}

export function candidateView(candidate: ApiModelCandidate, names: SkuNames): CandidateView {
  const { now_status: status, running_since: since, shelf_in_view: shelf, empty_table: table, unclear, verdict } = candidate;
  const stopped = status === "stopped";
  const missing = stopped ? "not recorded" : "not known yet";
  const unknown = (label: string): CandidateRow => ({ label, live: missing, next: missing });
  const none = stopped ? "none" : "none yet";
  const run =
    status === "running" ? `running${since ? ` since ${momentText(since)}` : ""}` : stopped ? "stopped" : "waiting to start";
  const waiting = verdict.state === "waiting";
  return {
    heading: `The new version, ${run}, on the same photos`,
    rows: [
      shelf
        ? {
            label: `Shelf in the photo, ${count(shelf.photos, "photo")}`,
            live: count(shelf.live_boxes, "box", "boxes"),
            next: count(shelf.candidate_boxes, "box", "boxes"),
          }
        : unknown("Shelf in the photo"),
      table
        ? {
            // by day too, when the shelf stands outside the frame: not only the empty table at night. About 0: a shelf
            // that is hidden for a moment is among them (2 of 120 photos on 08/12)
            label: `No shelf in the photo, ${count(table.photos, "photo")} (right is about 0)`,
            live: count(table.live_boxes, "box", "boxes"),
            next: count(table.candidate_boxes, "box", "boxes"),
          }
        : unknown("No shelf in the photo"),
      ...(unclear
        ? [
            {
              label: `Not clear if the shelf is in the photo, ${count(unclear.photos, "photo")}`,
              live: count(unclear.live_boxes, "box", "boxes"),
              next: count(unclear.candidate_boxes, "box", "boxes"),
            },
          ]
        : []),
      candidate.labelled_photos
        ? {
            label: `${count(candidate.labelled_photos, "labelled photo")}, ${count(candidate.units, "unit")}`,
            live: `${candidate.live_right.toLocaleString("en-US")} right`,
            next: `${candidate.candidate_right.toLocaleString("en-US")} right`,
          }
        : { label: "Labelled photos", live: none, next: none },
    ],
    note: `More boxes is not better by itself.${!stopped && waiting && verdict.missing.length ? ` ${verdictText(verdict)}` : ""}`,
    verdict: waiting ? null : verdictText(verdict, names),
    stopped: stopped ? stoppedWords(candidate) : null,
  };
}

// ---- Put live, Discard, Roll back ------------------------------------------------------------------------------------

export const ACTION_WORDS: Record<VersionAction, string> = { put_live: "Put live", discard: "Discard", rollback: "Roll back" };

export interface ActionButton {
  action: VersionAction;
  words: string;
  off: boolean;
  /** The API's sentence for why it may not be asked. */
  why: string | null;
}

/** The buttons an admin has and, under them, why any is off: one sentence when it is the same for all.
 * busy: a request is on its way or waits for the counting machine. */
export function buttonsView(page: VersionsPage, busy: boolean): { buttons: ActionButton[]; reasons: string[] } {
  const runs = page.candidate !== null && page.candidate.now_status !== "stopped";
  const shown: VersionAction[] = runs ? ["put_live", "discard", "rollback"] : ["rollback"];
  const buttons = shown.map((action) => {
    const why = page.versions.actions[action];
    return { action, words: ACTION_WORDS[action], off: busy || why !== null, why };
  });
  const first = buttons[0].why;
  const reasons =
    first !== null && buttons.every((b) => b.why === first)
      ? [first]
      : buttons.filter((b) => b.why !== null).map((b) => (buttons.length > 1 ? `${b.words}: ${b.why}` : (b.why as string)));
  return { buttons, reasons };
}

const RESTART_NOTE = "The counting worker restarts; counting pauses for about a minute.";

/** The question of a confirm step. A version that runs in parallel stops with a discard and with a roll back, and the
 * worker restarts for it (ops/decide.py). */
/** When the counting machine made the last switch, by its own answer; null when it is not known to the minute: the last
 * request was another one or failed, or live.json was changed by hand. As the backend's model_versions.switched_at. */
export function switchedAt({ request, last_result: result }: ApiVersionsState): string | null {
  const switched = request && request.action !== "discard" && result?.ok && result.request_id === request.id;
  return switched ? result.at : null;
}

/** back: for a roll back, when the last switch was, and whether the live version has changed since this admin last asked. */
export function confirmQuestion(
  action: VersionAction,
  candidate: Pick<ApiModelCandidate, "now_status"> | null,
  back: { until: string | null; changed: boolean } = { until: null, changed: false }
): string {
  const running = candidate?.now_status === "running";
  if (action === "put_live") return `Put the new version live? ${RESTART_NOTE}`;
  if (action === "rollback") {
    const ends = running ? " The parallel run of the new version ends too." : "";
    // rolling back swaps the two: a moment after a roll back this is the version just left, and the question says so
    const which = back.until ? `that was live until ${momentText(back.until)}` : "before";
    const changed = back.changed ? " The live version has changed since you last asked." : "";
    return `Roll back to the version ${which}?${changed}${ends} ${RESTART_NOTE}`;
  }
  const what = running ? "It stops running in parallel; the live version" : "The live version";
  return `Discard the new version? ${what} is not touched.${running ? ` ${RESTART_NOTE}` : ""}`;
}

export type RequestStatus = { kind: "idle" } | { kind: "waiting" } | { kind: "failed"; message: string };

/** Where the request in hand stands: the counting machine answers it by writing last_result with its id. */
export function requestStatus(state: ApiVersionsState): RequestStatus {
  const request = state.request;
  if (!request) return { kind: "idle" };
  const result = state.last_result;
  if (!result || result.request_id !== request.id) return { kind: "waiting" };
  return result.ok ? { kind: "idle" } : { kind: "failed", message: result.message };
}

const UNANSWERED = "No answer came back. The request may have been sent: look before you try again.";

/** What is said when a request was not answered with a yes. sure: the server itself said no; without an answer of its own
 * the request may have arrived all the same. stays: refused because the live version had changed, which the page shows as
 * soon as it is read again: the line stays beside it, or the next press would look like the first. */
export function requestError(err: unknown, action: VersionAction): { text: string; sure: boolean; stays: boolean } {
  const e = err as { name?: string; status?: number; code?: string } | null;
  if (e?.name !== "ApiError" || (e.status ?? 500) >= 500) return { text: UNANSWERED, sure: false, stays: false };
  const said = refusedText(err, "");
  const text = ACTION_WORDS[action] + (said ? ` was refused: "${said}"` : " could not be sent.");
  return { text, sure: true, stays: e.code === "LIVE_CHANGED" };
}

const SHOWN_WITHIN_MS = 60 * 1000;

/** Whether the page does not show a request yet that the server took: the page was read before it, or a moment too early.
 * A minute later, on the server's clock, another request has taken its place. */
export function requestUnseen(sent: ApiVersionRequest | null, state: ApiVersionsState, pageNow: string): boolean {
  return sent !== null && state.request?.id !== sent.id && Date.parse(pageNow) - Date.parse(sent.at) < SHOWN_WITHIN_MS;
}

/** A request an admin is asked to confirm. */
export interface Asking {
  question: string;
  /** The live version of the page it is asked from. */
  live: string | null;
  body: { camera_id: string; action: VersionAction; version_id?: string };
}

/** The question before a request goes out, and the request, both of the page the button was pressed on: read again while
 * the question stands, the page may show other versions, and Confirm must not mean those. For a roll back version_id is
 * the version it goes back to; the API refuses when that is no longer so. askedFrom: the live version of the page this
 * admin last asked from. */
export function askFor(action: VersionAction, page: VersionsPage & { camera_id: string | null }, askedFrom: string | null): Asking {
  const { state } = page.versions;
  const back = { until: switchedAt(state), changed: askedFrom !== null && askedFrom !== page.live_version };
  return {
    question: confirmQuestion(action, page.candidate, back),
    live: page.live_version,
    body: { camera_id: page.camera_id ?? "", action, version_id: action === "rollback" ? state.previous : page.candidate?.version },
  };
}

const QUIET_AFTER_MS = 3 * 60 * 1000; // the counting machine writes a sign of life every minute
const QUICK_FOR_MS = 2 * 60 * 1000; // a request is done within about a minute; after that, look less often

/** Whether the counting machine has stopped giving signs of life (or never gave one). */
export function runnerQuiet(seenAt: string | null | undefined, nowMs: number): boolean {
  const seen = seenAt ? Date.parse(seenAt) : NaN;
  return Number.isNaN(seen) || nowMs - seen > QUIET_AFTER_MS;
}

/** How long the block waits before it reads again: quickly only while a live machine works on a fresh request. */
export function pollDelay(p: { waiting: boolean; quiet: boolean; waitedMs: number }): number {
  return p.waiting && !p.quiet && p.waitedMs < QUICK_FOR_MS ? 5000 : 60000;
}

const ICT_OFFSET_MS = 7 * 3_600_000;

/** A moment as "09:05" today or "09:05, 28 Nov", on the store's clock, whatever offset it was written with. */
export function sinceText(iso: string | null | undefined, now: Date): string {
  const ms = iso ? Date.parse(iso) : NaN;
  if (Number.isNaN(ms)) return "—";
  return timeText(new Date(ms + ICT_OFFSET_MS).toISOString(), now);
}

/** That the counting machine is silent; nothing while no button can be pressed and no request waits. */
export function quietText(
  state: ApiVersionsState,
  actions: Record<VersionAction, string | null>,
  waiting: boolean,
  now: Date
): string | null {
  if (!runnerQuiet(state.runner_seen_at, now.getTime())) return null;
  if (!waiting && Object.values(actions).every((why) => why !== null)) return null;
  const since = state.runner_seen_at ? `since ${sinceText(state.runner_seen_at, now)}` : "yet";
  return `The counting machine has not answered ${since}. A request waits until it is back, and is dropped if that takes more than 30 minutes.`;
}

// ---- every version ---------------------------------------------------------------------------------------------------

/** Whether a version was trained with people's labels: the training run writes label_frames and labellers on it. */
export function versionLabelsText(v: { label_frames?: number; labellers?: number }): string {
  if (v.label_frames === undefined) return "Labels not recorded.";
  if (!v.label_frames) return "No people's labels in this version.";
  const photos = count(v.label_frames, "labelled photo");
  if (!v.labellers) return `Trained with ${photos}.`;
  return `Trained with ${photos} from ${count(v.labellers, "person", "people")}.`;
}

export interface VersionRow {
  id: string;
  name: string;
  /** The name is the version's own id. */
  raw: boolean;
  /** Its dates and status. */
  about: string;
  score: string | null;
  labels: string;
}

const dateOf = (iso: string): string => dayText(ictDay(new Date(iso)));
const sentence = (words: string): string => `${words.replace(/\.$/, "")}.`;

/** Every version of the camera, newest first as the API sends them. */
export function allVersionRows(page: VersionsPage): VersionRow[] {
  const { live_version: live, score, version_before: before } = page;
  return page.versions.items.map((v) => {
    const id = v.version_id;
    const name = versionName(id, page);
    const own = v.live_from ?? (id === before?.version ? before.live_from : null);
    // after a roll back the live version's own date is that of its first time
    const from = id === live ? (page.live_since ?? own) : own;
    const date = from
      ? `Live ${id === live ? "since" : "from"} ${dateOf(from)}`
      : v.created_at
        ? `Made ${dateOf(v.created_at)}`
        : null;
    const status =
      id === live && from
        ? null
        : v.status === "discarded" && v.decided_at
          ? `Discarded ${dateOf(v.decided_at)}`
          : v.status === "stopped"
            ? stoppedText(v)
            : statusText(v.status);
    let words: string | null = null;
    if (id === live && score) {
      const own = scoreWords(score);
      words = own ? `${own}.` : score.state === "none" ? noScoreText(score) : null;
    } else if (id === before?.version) {
      const own = scoreWords(before);
      words = own ? (hasScore(score) && !before.comparable ? CANNOT_COMPARE : `${own}.`) : null;
    }
    return {
      id,
      name,
      raw: name === id,
      about: [date, status].filter((part): part is string => part !== null).map(sentence).join(" "),
      score: words,
      labels: versionLabelsText(v),
    };
  });
}
