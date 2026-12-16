/**
 * The Label page's words and numbers, from what GET /label/home returns: each job's title, what it does, its facts and
 * its cost; the lead line; the tiles of what the person's answers did; and which job the page opens after one is done.
 * Plain functions: no React, no clock (today is passed in). Spec docs/superpowers/specs/2026-12-02-label-studio-design.md
 * 5.6. Nothing here ever puts an audit id into a text: some frames are hidden test frames.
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

/** The day in Vietnam at `now`, as YYYY-MM-DD. */
export function vietnamDay(now: Date): string {
  return new Date(now.getTime() + VIETNAM_MS).toISOString().slice(0, 10);
}

/** A job's title by its kind; a shelf job of `today` (Vietnam) is today's shelf. */
export function jobTitle(job: Pick<ApiLabelJob, "kind" | "day">, today: string): string {
  if (job.kind === "run") return "Questions from the training run";
  if (job.kind === "compare") return "Comparison frames";
  const on = job.day ? ` · ${dayLabel(job.day)}` : "";
  if (job.kind === "test_day") return `Test day${on}`;
  return job.day === today ? `Today's shelf${on}` : `Shelf${on}`;
}

/** The "What it does" sentence of each kind of job. */
export const WHAT_IT_DOES: Record<ApiLabelJob["kind"], string> = {
  run: "Decides what the next model learns. A can nobody answers is greyed out of the training pictures.",
  compare: "Helps decide sooner whether the new model version can go live.",
  test_day: "This day joins the fixed test that every new model must pass before it can go live.",
  shelf:
    "Keeps the accuracy numbers on the Model page current. Each flavour answer also adds a crop to the colour gallery.",
};

/** A job's facts line: the frames (shown first, in bold), then boxes, kept (when some) and closed (when some). The job's
 * frames all wait; `closed` is how many of them the server expects to close by themselves (a frame already closed is
 * no longer in the job). */
export function jobFacts(job: Pick<ApiLabelJob, "frames" | "boxes" | "kept" | "closed">): { lead: string; rest: string[] } {
  const rest = [plural(job.boxes, "box", "boxes")];
  if (job.kept > 0) rest.push(`${num(job.kept)} kept`);
  if (job.closed > 0) {
    rest.push(`${num(job.closed)} with nothing new will close by ${job.closed === 1 ? "itself" : "themselves"}`);
  }
  return { lead: plural(job.frames, "frame", "frames"), rest };
}

/** What a job costs: its answers ("about" when the number is an estimate) and its minutes. */
export function jobCost(job: Pick<ApiLabelJob, "asks" | "about" | "minutes">): { answers: string; time: string } {
  return { answers: `${job.about ? "about " : ""}${plural(job.asks, "answer", "answers")}`, time: `about ${job.minutes} min` };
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

export interface DidTile {
  key: "answers" | "run" | "checks";
  big: string;
  text: string;
  /** How far the bar is filled, 0 to 1 (the training-run tile only). */
  bar?: number;
}

/** The tiles of "What your answers did": answers always; the training run's progress when both of its numbers are
 * known; the checks once at least one was asked. No tile ever shows a null. */
export function didTiles(did: ApiLabelDid): DidTile[] {
  const tiles: DidTile[] = [
    {
      key: "answers",
      big: num(did.answers),
      text: `${did.answers === 1 ? "answer" : "answers"} from you covered ${plural(did.boxes, "box", "boxes")} on ${plural(
        did.frames,
        "frame",
        "frames"
      )}`,
    },
  ];
  if (did.clean_new !== null && did.min_clean_labels !== null) {
    tiles.push({
      key: "run",
      big: `${num(did.clean_new)} / ${num(did.min_clean_labels)}`,
      text: "flavour answers towards starting the next training run early",
      bar: did.min_clean_labels > 0 ? Math.min(1, did.clean_new / did.min_clean_labels) : 1,
    });
  }
  if (did.checks.asked > 0) {
    tiles.push({
      key: "checks",
      big: `${num(did.checks.same)} of ${num(did.checks.asked)}`,
      text: "checks gave the same answer as before (kept answers asked again)",
    });
  }
  return tiles;
}

/** "How it works", while answers are kept within the day. */
export const HOW_IT_WORKS = [
  "A unit you answered today keeps its answer while it stands at the same place and looks the same.",
  "You are asked only about new or changed spots: one key says what the unit is.",
  "One look for units the model missed, then Enter saves. A frame with nothing new never reaches you.",
];

/** "How it works" while keeping answers within the day is switched off. */
export const NOT_KEEPING = "Every box of a frame is asked for now; remembering answers within the day is not switched on yet.";

const samePath = (a: string, b: string) => (a.replace(/\/+$/, "") || "/") === (b.replace(/\/+$/, "") || "/");

/** Whether Enter on the page starts the first job, given the control that has the focus (`tag` lower case; `path` the
 * pathname of a link): none does; so does the menu link of this same page, where arriving from the menu leaves the
 * focus and its own Enter would only open the page again. Any other control keeps its own Enter: a job's own Start,
 * the camera selector, a field, a link elsewhere. */
export function pageEnterStarts(control: { tag: string; path?: string | null } | null, pathname: string): boolean {
  if (!control) return true;
  return control.tag === "a" && !!control.path && samePath(control.path, pathname);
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
