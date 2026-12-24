/**
 * The words of the Label page's frames card, from what GET /label/home returns: what waits and what it is for, which job
 * comes first, the chips of a day, the person's own count, and which job the page opens after one is done. Plain
 * functions: no React, no clock. Spec docs/superpowers/specs/2026-12-25-label-team-desk-design.md, section 3. Nothing
 * here ever puts an audit id into a text: some frames are hidden test frames.
 */

import type { ApiLabelDid, ApiLabelJob } from "./api-types";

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

export const framesText = (n: number) => plural(n, "frame", "frames");

/** The frames card's name. */
export const framesTitle = (frames: number): string => (frames > 0 ? `${framesText(frames)} to label` : "Frames to label");

/** What one frame of a job takes: its minutes over its frames, at least one. */
export function eachText(job: Pick<ApiLabelJob, "frames" | "minutes">): string {
  const minutes = Math.max(1, Math.round(job.minutes / Math.max(1, job.frames)));
  return `About ${num(minutes)} min each. Stop any time: saved frames stay saved.`;
}

/** Of a day's two frames each hour, one is for training. Said only where day frames wait. */
export function halfText(jobs: Pick<ApiLabelJob, "kind">[], training: boolean): string | null {
  if (!jobs.some((j) => j.kind === "shelf")) return null;
  return training ? "About half teach the next model." : "About half are saved to teach the next model; training is off now.";
}

/** Work that is no plain day is named before Start. A day is named under the picture; without one (pictured false) it is
 * named before Start too, so that it does not stand there alone. */
export const firstText = (job: Pick<ApiLabelJob, "kind" | "day">, pictured = true): string | null =>
  job.kind === "shelf" && pictured ? null : `First: ${jobTitle(job)}`;

/** The person's own frames; null with none. */
export const mineText = (did: Pick<ApiLabelDid, "frames" | "days">): string | null =>
  did.frames > 0 ? `You labelled ${framesText(did.frames)} in the last ${did.days} days.` : null;

/** How far the next training run is; null while the loop is off. */
export function towardsText(did: Pick<ApiLabelDid, "clean_new" | "min_clean_labels">): string | null {
  if (did.clean_new === null || did.min_clean_labels === null) return null;
  return `${num(did.clean_new)} of ${num(did.min_clean_labels)} flavour answers towards the next training run.`;
}

/** What a kind of job is for, true whether the training loop is on or off. */
export function kindSentence(kind: ApiLabelJob["kind"], training: boolean): string {
  if (kind === "run") {
    return training
      ? "Decides what the next model learns. A can nobody answers is greyed out of the training pictures."
      : "Questions from a training run. Training is switched off, so these answers are stored and change nothing yet.";
  }
  if (kind === "compare") return "Helps decide sooner whether the new model version can go live.";
  if (kind === "test_day") return "This day joins the fixed test that every new model must pass before it can go live.";
  return "Name the products in each photo. Your answers are compared with the camera's to see how accurate it is.";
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
 * failed (frames labelled a moment ago are still in it), not under an open studio or the window of the alerts, and not on
 * a screen too narrow for the studio. */
export function mayStart(state: { reading: boolean; failed: boolean; open: boolean; alerts: boolean; narrow: boolean }): boolean {
  return !state.reading && !state.failed && !state.open && !state.alerts && !state.narrow;
}

/** Which of the page's two cards stands on top; null while that, or what it looks like, is not known: the page then shows one
 * grey card, so that no card changes places and no place for a picture comes and goes. frames: how many jobs the list
 * holds, null while it was not read. alertsKnown: the answers are counted, or the alerts could not be read. shown: the
 * cards are on the page already. */
export function topCard(read: { frames: number | null; listFailed: boolean; alertsKnown: boolean; shown: boolean }): "frames" | "alerts" | null {
  if (read.frames === null) return read.listFailed ? "frames" : null; // the failure is said on top
  if (read.frames > 0) return "frames";
  return read.alertsKnown || read.shown ? "alerts" : null;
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

/** A run of jobs, begun by Start or Enter: closed after its last frame, the studio goes on with the next job from the list
 * read again. Anything else asked for meanwhile ends the run (stop): the studio must not open by itself behind the window
 * of the alerts, where both would hear the same keys and an answer about an alert would label a frame nobody looks at. */
export function jobRun() {
  let opened = new Set<string>();
  let waits = false; // the next read of the list opens the next job
  return {
    start(ids: string[]) {
      opened = new Set(ids);
      waits = false;
    },
    closed(goesOn: boolean) {
      waits = goesOn;
    },
    stop() {
      waits = false;
    },
    /** The frames to open now that the list was read, else null. */
    next(jobs: Pick<ApiLabelJob, "audit_ids">[]): string[] | null {
      if (!waits) return null;
      waits = false;
      const ids = nextJob(jobs, opened);
      ids?.forEach((id) => opened.add(id));
      return ids;
    },
  };
}
