/**
 * Words and small rules for the Model page's "Model versions" block: the live version, the candidate that runs in
 * parallel with it, and what a team admin may ask for. The backend decides what is allowed (model_versions.can);
 * these only say what to show.
 */
// Imports are relative so Node can run the unit tests without the Next.js path aliases.
import type { ApiVerdict, ApiVersionTally, ApiVersionsState } from "./api-types";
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
export function verdictText(v: ApiVerdict, names: Record<string, string> = {}): string {
  if (v.state === "waiting") return `Needs ${v.missing.join(" and ")} before a decision.`;
  if (v.state === "better") return "Better than the live version";
  if (v.state === "no_difference") return "No difference seen";
  const fell = v.sku_drops.map((sku) => names[sku] ?? sku);
  return fell.length
    ? `Worse than the live version: ${fell.join(", ")} fell more than 5 points behind`
    : "Worse than the live version";
}

/** Whether the "Put live" button is enabled. */
export function canPutLive(v: ApiVerdict | null, isAdmin: boolean, busy: boolean): boolean {
  return isAdmin && !busy && v !== null && (v.state === "better" || v.state === "no_difference");
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "3 days, 31 frames judged". */
export function runLine(tally: Pick<ApiVersionTally, "days" | "frames">): string {
  return `${plural(tally.days, "day", "days")}, ${plural(tally.frames, "frame", "frames")} judged`;
}

const ICT_OFFSET_MS = 7 * 3_600_000;

/** A moment as "09:05" today or "09:05, 28 Nov", on the store's clock, whatever offset it was written with. */
export function sinceText(iso: string | null | undefined, now: Date): string {
  const ms = iso ? Date.parse(iso) : NaN;
  if (Number.isNaN(ms)) return "—";
  return timeText(new Date(ms + ICT_OFFSET_MS).toISOString(), now);
}

const DAY_MS = 24 * 3_600_000;

/** Added to the confirm step when the last photo is over a day old: the counter is not running to answer. */
export function noPhotoNote(lastPhoto: string | null | undefined, now: Date): string | null {
  const taken = lastPhoto ? Date.parse(lastPhoto) : NaN;
  if (Number.isNaN(taken) || now.getTime() - taken <= DAY_MS) return null;
  return `No photo since ${timeText(lastPhoto!, now)}. This waits until the counter runs again, and blocks other requests.`;
}

/** "Made 10 Dec" from a version's created_at; null without one. */
export function madeText(createdAt?: string | null): string | null {
  const ms = createdAt ? Date.parse(createdAt) : NaN;
  return Number.isNaN(ms) ? null : `Made ${dayText(ictDay(new Date(ms)))}`;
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

export interface SkuRow {
  key: string;
  name: string;
  units: number;
  liveRight: number;
  candRight: number;
}

/** The comparison per product, most judged units first. */
export function skuRows(perSku: ApiVersionTally["per_sku"], names: Record<string, string>): SkuRow[] {
  return Object.entries(perSku)
    .map(([key, row]) => ({
      key,
      name: names[key] ?? key,
      units: row.units,
      liveRight: row.live_right,
      candRight: row.cand_right,
    }))
    .sort((a, b) => b.units - a.units || a.name.localeCompare(b.name));
}

/** Whether a version was trained with people's labels: the training run writes label_frames and labellers on it. */
export function versionLabelsText(v: { label_frames?: number; labellers?: number }): string {
  if (!v.label_frames) return "No people's labels in this version.";
  const frames = `${v.label_frames} labelled ${v.label_frames === 1 ? "frame" : "frames"}`;
  if (!v.labellers) return `Trained with ${frames}.`;
  return `Trained with ${frames} from ${v.labellers} ${v.labellers === 1 ? "person" : "people"}.`;
}
