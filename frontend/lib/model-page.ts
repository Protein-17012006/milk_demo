// What every part of the Model page shares: the thresholds, how small samples are written, the words for dates,
// products and versions, the top line, the order of the blocks, and what the two API routes are asked for.
// Spec 2026-12-25-model-page-design, 3 and 4.

import type { ApiModelDisplay } from "./api-types";
import { readingOf } from "./reading-line.ts";
import { dayText } from "./time.ts";

export const MODEL_RULES = {
  /** A score needs this many photos with goods, of this many days; from fullDays on it is no longer early. */
  photos: 30,
  days: 3,
  fullDays: 7,
  /** So many days of running without labels and the score is old. */
  runningDays: 7,
  /** Under fewUnits units (or under days days) a count is written "44 of 44"; under shareUnits units, or on a day of
   * under fewPhotosOfDay photos, the bar is pale and the size of the sample stands beside it. */
  fewUnits: 30,
  shareUnits: 100,
  fewPhotosOfDay: 8,
  /** With a newest photo older than this the versions cannot be changed (the backend says so in actions). */
  offHours: 24,
} as const;

/** How much a sample carries. days: of a number over several days; photos: of the number of one day. */
export function sampleOf({ of, days, photos }: { of: number; days?: number; photos?: number }): "few" | "pale" | "full" {
  if (of < MODEL_RULES.fewUnits || (days !== undefined && days < MODEL_RULES.days)) return "few";
  return of < MODEL_RULES.shareUnits || (photos !== undefined && photos < MODEL_RULES.fewPhotosOfDay) ? "pale" : "full";
}

/** "44 of 44" for a small sample, "87%" for a larger one; null (unknown, never 0) without a sample. */
export function shareText(n: number | null | undefined, of: number | null | undefined, sample: { days?: number } = {}): string | null {
  if (n === null || n === undefined || !of) return null;
  return sampleOf({ of, ...sample }) === "few" ? `${n.toLocaleString("en-US")} of ${of.toLocaleString("en-US")}` : `${Math.round((n / of) * 100)}%`;
}

/** "18 Dec", "10–18 Dec", "26 Nov to 4 Dec". */
export function dateRange(from: string, to: string): string {
  if (from.slice(0, 10) === to.slice(0, 10)) return dayText(from);
  return from.slice(0, 7) === to.slice(0, 7) ? `${Number(from.slice(8, 10))}–${dayText(to)}` : `${dayText(from)} to ${dayText(to)}`;
}

export function noScoreText(score: { photos_with_goods: number; newest_labelled_photo: string | null }): string {
  const from = score.newest_labelled_photo ? dayText(score.newest_labelled_photo) : null;
  // none of them counts, yet a photo is labelled: "0 photos labelled" would not be true
  if (score.photos_with_goods === 0 && from) return `No score yet: 0 of ${MODEL_RULES.photos} photos count so far, the newest labelled one from ${from}.`;
  const newest = from ? `, the newest from ${from}` : "";
  const short =
    score.photos_with_goods < MODEL_RULES.photos
      ? `${score.photos_with_goods} of ${MODEL_RULES.photos} photos labelled`
      : `the labelled photos are from fewer than ${MODEL_RULES.days} days`;
  return `No score yet: ${short}${newest}.`;
}

export const earlyScoreText = (days: number): string => `Early score, ${days} days`;

export const oldScoreText = (to: string): string => `Score from photos up to ${dayText(to)}. It may not hold today.`;

export type SkuNames = Record<string, string>;

/** The product's full name; the model's label where the API knows no name. */
export const productName = (sku: string, names: SkuNames): string => names[sku] ?? sku;

const short = (name: string): string =>
  name
    .replace(/^Slide /, "")
    .split(/\s+(?:100%|Sữa)\s/)[0]
    .replace(/\s+\d+\s*(?:g|ml)\b.*$/i, "");

/** "Cheese", "TH true MILK"; the full name where the short one would fit another product of `among`. */
export function shortName(sku: string, names: SkuNames, among: string[] = []): string {
  const own = short(productName(sku, names));
  return among.some((other) => other !== sku && short(productName(other, names)) === own) ? productName(sku, names) : own;
}

export const liveTitle = (liveSince: string | null): string => (liveSince ? `Live version, since ${dayText(liveSince)}` : "Live version");

interface PageVersions {
  live_version: string | null;
  version_before: { version: string } | null;
  candidate: { version: string } | null;
}

/** The live version, the one before and the new one are named by their part; any older one keeps its own name. */
export function versionName(version: string, page: PageVersions): string {
  if (version === page.live_version) return "Live version";
  if (version === page.version_before?.version) return "Version before";
  return version === page.candidate?.version ? "New version" : version;
}

export interface TopLine {
  text: string;
  note: string | null;
  /** The last reading is old: the line is orange. */
  old: boolean;
  /** The camera is counting right now. */
  counting: boolean;
  /** "Everything below is about 10–18 Dec.", while the camera is quiet. */
  more: string | null;
}

/** The line under the page's name (3.1): the one of Home, with what the rest of the page is about. */
export function topLine(
  page: {
    display: ApiModelDisplay | null;
    score: { from: string | null; to: string | null; state?: string } | null;
    days?: { day: string }[];
  },
  now: Date,
  /** The page could not be read again: what it last said is not said to be so now. */
  unread = false
): TopLine {
  const display = page.display;
  const reading = readingOf(display ? [{ ...display, store_id: display.store_id ?? "" }] : [], now);
  const counting = !unread && !reading.old && reading.note === null;
  const lead = unread || reading.at === null ? "" : reading.old ? "Not counting. " : counting ? "Counting. " : "";
  const { from, to, state } = page.score ?? { from: null, to: null, state: undefined };
  // not so while a day after the score's last one is on the page
  const newer = to !== null && page.days?.[0] !== undefined && page.days[0].day > to;
  return {
    text: lead + reading.text,
    note: reading.note,
    old: reading.old,
    counting,
    more:
      !unread && reading.old && reading.at !== null && from && to && state !== "none" && !newer
        ? `Everything below is about ${dateRange(from, to)}.`
        : null,
  };
}

export type ModelBlock = "score" | "days" | "rely" | "version";

/** A new version that runs beside the live one stands right under the first card. */
export function blockOrder(candidate: { now_status: string } | null): ModelBlock[] {
  return candidate?.now_status === "running" ? ["score", "version", "days", "rely"] : ["score", "days", "rely", "version"];
}

/** What the photo window is asked to show. Without any field: every photo of the live version's score. */
export interface PhotoFilter {
  /** The places of one lost group: the group's key. */
  group?: string;
  /** The error: "lost" is missed or called something else. Without it: all. */
  kind?: "lost" | "missed" | "wrong_name" | "right" | "hidden";
  /** "2026-12-18": the photos of one day. */
  day?: string;
  /** A version_id; the live version without it. */
  version?: string;
  /** A product's model label. */
  sku?: string;
  /** The place the window opens at: an audit id and a point of its frame. */
  start?: { photo: string; x: number; y: number };
}

export interface PhotosQuery {
  cameraId?: string;
  version?: string;
  from?: string;
  to?: string;
}

interface PageDays extends PageVersions {
  camera_id: string | null;
  score: { from: string | null; to: string | null } | null;
  version_before: { version: string; from: string | null; to: string | null } | null;
  days: { day: string; version: string }[];
}

/** The photos a filter needs: of one day, or of the days the version's score was counted on, so that the numbers of the
 * window are those of the button that opened it. */
export function photosQuery(filter: PhotoFilter, page: PageDays): PhotosQuery {
  const version = filter.version ?? (filter.day ? page.days.find((d) => d.day === filter.day)?.version : undefined) ?? page.live_version ?? undefined;
  const scored = version === page.live_version ? page.score : version === page.version_before?.version ? page.version_before : null;
  return {
    cameraId: page.camera_id ?? undefined,
    version,
    from: filter.day ?? scored?.from ?? undefined,
    to: filter.day ?? scored?.to ?? undefined,
  };
}

const path = (route: string, params: [string, string | undefined][]): string => {
  const asked = new URLSearchParams(params.filter((p): p is [string, string] => Boolean(p[1]))).toString();
  return asked ? `${route}?${asked}` : route;
};

export const modelPagePath = (cameraId?: string): string => path("/model/page", [["camera_id", cameraId]]);

export const modelPhotosPath = ({ cameraId, version, from, to }: PhotosQuery): string =>
  path("/model/photos", [["camera_id", cameraId], ["version", version], ["from", from], ["to", to]]);
