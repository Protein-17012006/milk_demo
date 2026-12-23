/**
 * The Label page's words and numbers, from what GET /label/home returns: the line of what waits, what each kind of job
 * does, the rows and which of them fold, what the person's answers did, and which job the page opens after one is done.
 * Plain functions: no React, no clock (the time is passed in). Spec docs/superpowers/specs/2026-12-23-website-tidy-design.md
 * 4.5. Nothing here ever puts an audit id into a text: some frames are hidden test frames.
 */

import type { ApiLabelDid, ApiLabelJob } from "./api-types";
import { ageText, ictDay } from "./time.ts";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const VIETNAM_MS = 7 * 3600 * 1000; // UTC+7, no summer time

const num = (n: number) => n.toLocaleString("en-US");
const plural = (n: number, one: string, many: string) => `${num(n)} ${n === 1 ? one : many}`;
const pad = (n: number) => String(n).padStart(2, "0");

/** "2026-12-04…" → "Fri 4 Dec" (weekday by Sakamoto's method: no clock, no time zone); text that is not a day is
 * returned as its first 10 characters. */
export function dayLabel(timestamp: string): string {
  const [y, m, d] = timestamp.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return timestamp.slice(0, 10);
  const t = [0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4];
  const yy = m < 3 ? y - 1 : y;
  const weekday = (yy + Math.floor(yy / 4) - Math.floor(yy / 100) + Math.floor(yy / 400) + t[m - 1] + d) % 7;
  return `${WEEKDAYS[weekday]} ${d} ${MONTHS[m - 1]}`;
}

/** A row's name: a shelf row is its day, the other jobs say what they are. */
export function jobTitle(job: Pick<ApiLabelJob, "kind" | "day">): string {
  if (job.kind === "run") return "Questions from the training run";
  if (job.kind === "compare") return "Comparison frames";
  if (job.kind === "test_day") return job.day ? `Test day · ${dayLabel(job.day)}` : "Test day";
  return job.day ? dayLabel(job.day) : "Shelf frames";
}

/** Whether the training loop is on: only then does the API send the number of labels the next run waits for. */
export const trainingOn = (did: Pick<ApiLabelDid, "min_clean_labels">): boolean => did.min_clean_labels !== null;

const framesText = (n: number) => plural(n, "frame", "frames");

/** The line under the page's name: how many frames wait and how old the newest day is. */
export function headText(jobs: Pick<ApiLabelJob, "frames" | "day">[], now: Date): string {
  if (jobs.length === 0) return "Nothing to label. New frames come while the camera is on, two every opening hour.";
  const waiting = `${framesText(jobs.reduce((n, j) => n + j.frames, 0))} to label`;
  const newest = jobs.reduce<string>((last, j) => (j.day && j.day > last ? j.day : last), "");
  if (!newest) return waiting;
  // a day has no time of its own: today's is "today", never "10 h ago"
  const age = newest.slice(0, 10) >= ictDay(now) ? "today" : ageText(newest, now);
  return `${waiting}, newest from ${dayLabel(newest)} (${age})`;
}

/** What a kind of job does, one sentence or a few, true whether the training loop is on or off. */
export function kindSentence(kind: ApiLabelJob["kind"], training: boolean): string {
  if (kind === "run") {
    return training
      ? "Decides what the next model learns. A can nobody answers is greyed out of the training pictures."
      : "Questions from a training run. Training is switched off, so these answers are stored and change nothing yet.";
  }
  if (kind === "compare") return "Helps decide sooner whether the new model version can go live.";
  if (kind === "test_day") return "This day joins the fixed test that every new model must pass before it can go live.";
  const last = training
    ? "The training one teaches the next model your flavour answers."
    : "The training one changes nothing while training is off; its answers are stored.";
  return `Each opening hour gives two frames. The scored one counts in the accuracy on Model and in Reliability. ${last}`;
}

/** A row's facts: the frames; the boxes only where some answers are kept or some frames close by themselves, which is
 * what makes the number of boxes mean something. The job's frames all wait; `closed` is how many of them the server
 * expects to close by themselves. */
export function jobFacts(job: Pick<ApiLabelJob, "frames" | "boxes" | "kept" | "closed">): string {
  const parts = [framesText(job.frames)];
  if (job.kept > 0 || job.closed > 0) parts.push(plural(job.boxes, "box", "boxes"));
  if (job.kept > 0) parts.push(`${num(job.kept)} kept`);
  if (job.closed > 0) {
    parts.push(`${num(job.closed)} with nothing new will close by ${job.closed === 1 ? "itself" : "themselves"}`);
  }
  return parts.join(" · ");
}

/** "about 53 min" up to 89 minutes, then in half hours, "about 1.5 h". */
const timeText = (minutes: number) => (minutes < 90 ? `about ${num(minutes)} min` : `about ${num(Math.round(minutes / 30) / 2)} h`);

/** What a job costs: its answers ("about" when the number is an estimate) and its time. */
export function jobCost(job: Pick<ApiLabelJob, "asks" | "about" | "minutes">): string {
  return `${job.about ? "about " : ""}${plural(job.asks, "answer", "answers")}, ${timeText(job.minutes)}`;
}

const DAYS_SHOWN = 3;

/** The rows shown and the rows behind the fold, both in the server's order: the newest three shelf days stay out, and
 * every job that is not a shelf day. One older day alone is not worth a fold. */
export function foldDays(jobs: ApiLabelJob[]): { shown: ApiLabelJob[]; folded: ApiLabelJob[] } {
  const older = jobs.filter((j) => j.kind === "shelf").slice(DAYS_SHOWN);
  if (older.length < 2) return { shown: jobs, folded: [] };
  return { shown: jobs.filter((j) => !older.includes(j)), folded: older };
}

/** The fold's name: "12 older days, back to Fri 4 Dec". */
export function foldText(folded: Pick<ApiLabelJob, "day">[]): string {
  const oldest = folded.reduce<string>((first, j) => (j.day && (!first || j.day < first) ? j.day : first), "");
  return `${plural(folded.length, "older day", "older days")}${oldest ? `, back to ${dayLabel(oldest)}` : ""}`;
}

/** The due chip, "closes Sat 21:00" in Vietnam time; null without a due time; a time that cannot be read is shown as
 * it is. */
export function dueText(due: string | null): string | null {
  if (!due) return null;
  const at = Date.parse(due);
  if (Number.isNaN(at)) return `closes ${due}`;
  const vn = new Date(at + VIETNAM_MS);
  return `closes ${WEEKDAYS[vn.getUTCDay()]} ${pad(vn.getUTCHours())}:${pad(vn.getUTCMinutes())}`;
}

/** The chip for cans the slow loop found far from every known flavour; null unless there is at least one. */
export function farText(far: number | null): string | null {
  if (typeof far !== "number" || !(far > 0)) return null;
  return `${num(far)} ${far === 1 ? "can matches" : "cans match"} no known flavour`;
}

/** The lead line under "Today's work", in three parts so the page can put the answers in bold. */
export function leadText(jobs: Pick<ApiLabelJob, "asks" | "minutes">[]): { before: string; strong: string; after: string } {
  if (jobs.length === 0) return { before: "Nothing waits.", strong: "", after: "" };
  const asks = jobs.reduce((n, j) => n + j.asks, 0);
  const minutes = jobs.reduce((n, j) => n + j.minutes, 0);
  return {
    before: jobs.length === 1 ? "1 job: " : `${jobs.length} jobs, most useful first: `,
    strong: `about ${plural(asks, "answer", "answers")}`,
    after: `, roughly ${plural(minutes, "minute", "minutes")}.`,
  };
}

/** What the person's answers did, in one sentence or two. */
export function didText(did: ApiLabelDid): string[] {
  if (did.frames === 0) return [`You have labelled no frame in the last ${did.days} days.`];
  const training = trainingOn(did);
  const mine = `You labelled ${framesText(did.frames)} in the last ${did.days} days`;
  const parts: string[] = [];
  if (typeof did.scored === "number") {
    if (did.scored > 0) parts.push(`${num(did.scored)} ${did.scored === 1 ? "counts" : "count"} in the accuracy on Model`);
    const rest = did.frames - did.scored;
    if (rest > 0) {
      parts.push(`${num(rest)} ${rest === 1 ? "is" : "are"} for training${training ? "" : ", which is switched off"}`);
    }
  }
  const lines = [parts.length ? `${mine}: ${parts.join(", ")}.` : `${mine}.`];
  if (did.clean_new !== null && did.min_clean_labels !== null) {
    lines.push(`${num(did.clean_new)} of ${num(did.min_clean_labels)} flavour answers towards starting the next training run early.`);
  } else if (did.checks.asked > 0) {
    lines.push(`${num(did.checks.same)} of ${num(did.checks.asked)} checks gave the same answer as before.`);
  }
  return lines;
}

/** "How it works", while answers are kept within the day. */
export const HOW_IT_WORKS = [
  "A unit you answered today keeps its answer while it stands at the same place and looks the same.",
  "You are asked only about new or changed spots: one key says what the unit is.",
  "One look for units the model missed, then Enter saves. A frame with nothing new never reaches you.",
];

/** "How it works" while every box of a frame is asked. */
export const ASKS_EVERY_BOX = [
  "Say what each box is: one key per product, 3 for not our product, 4 when you can't tell (behind the blur, for example).",
  "Then click every unit that has no box, and press Enter to save.",
];

const samePath = (a: string, b: string) => (a.replace(/\/+$/, "") || "/") === (b.replace(/\/+$/, "") || "/");

/** Whether Enter on the page starts the first job, given the control that has the focus (`tag` lower case; `path` the
 * pathname of a link): none does; so does the menu link of this same page, where arriving from the menu leaves the
 * focus and its own Enter would only open the page again. Any other control keeps its own Enter: a job's own Start,
 * the camera selector, a field, a link elsewhere. */
export function pageEnterStarts(control: { tag: string; path?: string | null } | null, pathname: string): boolean {
  if (!control) return true;
  return control.tag === "a" && !!control.path && samePath(control.path, pathname);
}

/** Whether a row may open the studio, by its button or by Enter: not from a list that is read again or whose new read
 * failed (frames labelled a moment ago are still in it), not under an open studio, and not on a screen too narrow for
 * the studio. */
export function mayStart(state: { reading: boolean; failed: boolean; open: boolean; narrow: boolean }): boolean {
  return !state.reading && !state.failed && !state.open && !state.narrow;
}

/** After a job is done: the frames of the first job (in the reloaded worklist) that has one not yet opened in this
 * run, else null. A frame opened and left pending (its picture failed, say) is not opened again in the same run. */
export function nextJob(jobs: Pick<ApiLabelJob, "audit_ids">[], opened: ReadonlySet<string>): string[] | null {
  for (const job of jobs) {
    const ids = job.audit_ids.filter((id) => !opened.has(id));
    if (ids.length > 0) return ids;
  }
  return null;
}
