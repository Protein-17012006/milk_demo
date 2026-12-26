// The sums and words of the Model page's photo window: which marks a filter means, the places they stand at, the numbers
// of the title and the list, and the answers kept for reopening. Spec 2026-12-25-model-page-design, 3.8.

import type { ApiModelDay, ApiModelPage, ApiModelPhoto, ApiPhotoMark } from "./api-types";
import { shortName, type PhotoFilter, type PhotosQuery, type SkuNames } from "./model-page.ts";
import { dayText } from "./time.ts";

/**
 * Whether the filter means this mark. Product and area are those of the mark itself, never of most of its place. A photo
 * whose missed units were not marked is in no number of the page, so none of its marks counts.
 */
export function matches(mark: ApiPhotoMark, photo: ApiModelPhoto, filter: PhotoFilter): boolean {
  if (!photo.missed_marked || mark.place === null) return false;
  if (filter.day && photo.day !== filter.day) return false;
  if (filter.group && mark.group !== filter.group) return false;
  if (filter.sku && mark.sku !== filter.sku) return false;
  if (!filter.kind) return true;
  return filter.kind === "lost" ? isLost(mark) : mark.result === filter.kind;
}

const isLost = (mark: ApiPhotoMark) => mark.result === "missed" || mark.result === "wrong_name";

/** A filter of a day and nothing else: every photo of the day, whether it has marks or not. */
export const showsPhotos = (filter: PhotoFilter): boolean => !filter.group && !filter.kind && !filter.sku;

/** One photo of a row's strip, with the mark the row's unit has on it. */
export interface Shot {
  photo: ApiModelPhoto;
  mark: ApiPhotoMark | null;
  matched: boolean;
}

/** One line of the list: a place (one unit standing in one spot for a day), or a photo that has no place. */
export interface Row {
  key: string;
  day: string;
  lone: boolean;
  /** The marks the filter means; the list's total is their sum. */
  count: number;
  shots: Shot[];
}

/** The places the filter means, those lost in most photos first. A view of a day ends with the photos without a place. */
export function buildRows(photos: ApiModelPhoto[], filter: PhotoFilter): Row[] {
  const byTime = [...photos].sort((a, b) => a.taken_at.localeCompare(b.taken_at));
  const places = new Map<string, { day: string; x: number; marks: Map<string, ApiPhotoMark> }>();
  for (const photo of byTime) {
    if (!photo.missed_marked) continue;
    for (const mark of photo.marks) {
      if (mark.place === null) continue;
      const place = places.get(mark.place) ?? { day: photo.day, x: mark.x, marks: new Map<string, ApiPhotoMark>() };
      place.marks.set(photo.id, mark);
      places.set(mark.place, place);
    }
  }
  const rows: (Row & { lost: number; x: number })[] = [];
  for (const [key, place] of places) {
    const shots = byTime
      .filter((photo) => photo.day === place.day && photo.missed_marked)
      .map((photo): Shot => {
        const mark = place.marks.get(photo.id) ?? null;
        return { photo, mark, matched: mark !== null && matches(mark, photo, filter) };
      });
    const found = shots.filter((s) => s.matched);
    if (found.length === 0) continue;
    const lost = found.filter((s) => s.mark && isLost(s.mark)).length;
    rows.push({ key, day: place.day, lone: false, count: found.length, shots, lost, x: place.x });
  }
  rows.sort((a, b) => b.lost - a.lost || b.count - a.count || a.day.localeCompare(b.day) || a.x - b.x);
  const out: Row[] = rows.map(({ key, day, lone, count, shots }) => ({ key, day, lone, count, shots }));
  if (!showsPhotos(filter)) return out;
  for (const photo of byTime) {
    if (filter.day && photo.day !== filter.day) continue;
    if (photo.missed_marked && photo.marks.some((m) => m.place !== null)) continue;
    out.push({ key: photo.id, day: photo.day, lone: true, count: 0, shots: [{ photo, mark: null, matched: false }] });
  }
  return out;
}

export const unitsIn = (rows: Row[]): number => rows.reduce((sum, row) => sum + row.count, 0);

export const placesIn = (rows: Row[]): number => rows.filter((row) => !row.lone).length;

const clock = (takenAt: string) => takenAt.slice(11, 16);

export function rowText(row: Row, filter: PhotoFilter, names: SkuNames, among: string[]): string {
  if (row.lone) {
    const { photo } = row.shots[0];
    const why = photo.missed_marked ? "No marked units." : "Missed units were not marked in this photo.";
    return `${clock(photo.taken_at)}, ${dayText(row.day)}. ${why}`;
  }
  const found = row.shots.filter((s) => s.matched).map((s) => s.mark as ApiPhotoMark);
  // a day's view holds every mark of a place: what was lost is what the line is about
  const lost = found.filter(isLost);
  const meant = showsPhotos(filter) && lost.length > 0 ? lost : found;
  // "Right in 2 of 5": the photos where nobody could name the unit are not among the right ones
  const right = meant.filter((m) => m.result === "right");
  const told = right.length > 0 && meant.every((m) => m.result !== "missed" && m.result !== "wrong_name") ? right : meant;
  const hidden = row.shots.filter((s) => s.mark?.result === "hidden").length;
  const there = row.shots.filter((s) => s.mark !== null).length;
  const of = told.length === there ? (there === 1 ? "the 1 photo" : `all ${there} photos`) : `${told.length} of ${there} photos`;
  const unnamed = hidden > 0 && told.some((m) => m.result !== "hidden") ? `, too hidden to name in ${hidden}` : "";
  const tail = `in ${of}${unnamed}, ${dayText(row.day)}.`;
  const many = (skus: (string | null)[]) => {
    const counts = new Map<string, number>();
    for (const sku of skus) if (sku !== null) counts.set(sku, (counts.get(sku) ?? 0) + 1);
    return [...counts.keys()].sort((a, b) => (counts.get(b) as number) - (counts.get(a) as number)).map((sku) => shortName(sku, names, among)).join(" and ");
  };
  const name = many(told.map((m) => m.sku)) || "Too hidden to name";
  const results = new Set(told.map((m) => m.result));
  if (results.has("wrong_name") && results.size === 1)
    return `Really ${name}. Called ${many(told.map((m) => m.said)) || "something else"} ${tail}`;
  if (results.has("wrong_name")) return `${name}. Missed or called something else ${tail}`;
  if (results.has("right")) return `${name}. Right ${tail}`;
  // "missed", and "hidden": a unit the model missed that nobody could name
  // a group's line counts this group's photos only: the unit may be lost elsewhere in others
  const here = filter.group && row.shots.some((s) => !s.matched && s.mark !== null && isLost(s.mark)) ? "here " : "";
  return `${name}. Missed ${here}${tail}`;
}

/** Where the window opens: the row and photo that hold the very mark pressed; else the first photo of the first row. */
export function startAt(rows: Row[], start?: PhotoFilter["start"]): { row: number; shot: number } {
  if (start) {
    for (let row = 0; row < rows.length; row++) {
      const shot = rows[row].shots.findIndex((s) => s.photo.id === start.photo && s.mark?.x === start.x && s.mark?.y === start.y);
      if (shot >= 0) return { row, shot };
    }
  }
  return { row: 0, shot: rows.length ? firstShot(rows[0]) : 0 };
}

/** The photo a row opens on: the first that the filter means and that can be shown. */
export function firstShot(row: Row): number {
  const shown = row.shots.findIndex((s) => s.matched && s.photo.url !== null);
  return Math.max(shown >= 0 ? shown : row.shots.findIndex((s) => s.matched), 0);
}

export const stepRow = (at: number, by: -1 | 1, count: number): number => (count ? (at + by + count) % count : 0);

// --- the numbers ----------------------------------------------------------------------------------------

export interface Numbers {
  units: number | null;
  places: number | null;
  photos: number | null;
}

type Counts = { right: number | null; missed: number | null; wrong_name: number | null };

function ofKind(counts: Counts, kind: NonNullable<PhotoFilter["kind"]>, hidden: number | null): number | null {
  if (kind === "hidden") return hidden;
  if (kind !== "lost") return counts[kind];
  return counts.missed === null || counts.wrong_name === null ? null : counts.missed + counts.wrong_name;
}

/** What the page itself says of the filter: the number on the button that opened the window. null: the page has none. */
export function expectedNumbers(filter: PhotoFilter, version: string | undefined, page: ApiModelPage): Numbers {
  const none: Numbers = { units: null, places: null, photos: null };
  const live = version === page.live_version;
  const day: ApiModelDay | undefined = filter.day ? page.days.find((d) => d.day === filter.day && d.version === version) : undefined;
  if (filter.group) {
    const group = live ? page.groups?.find((g) => g.key === filter.group) : undefined;
    if (!group || filter.sku) return none;
    if (filter.day) return { ...none, units: group.by_day[filter.day]?.[0] ?? 0 };
    return { ...none, units: group.lost, places: group.places };
  }
  if (showsPhotos(filter)) return { ...none, photos: day?.photos ?? null };
  if (filter.day) {
    if (!day) return none;
    if (!filter.sku) return { ...none, units: ofKind(day, filter.kind!, day.too_hidden_to_name) };
    if (day.state !== undefined && day.state !== "scored") return none;
    const product = day.by_product[filter.sku] ?? { of: 0, right: 0, missed: 0, wrong_name: 0 };
    return { ...none, units: filter.kind ? ofKind(product, filter.kind, 0) : product.of };
  }
  const score = live ? page.score : version === page.version_before?.version ? page.version_before : null;
  if (!score) return none;
  if (!filter.sku) return { ...none, units: ofKind(score, filter.kind!, score.too_hidden_to_name) };
  const product = live ? page.products?.find((p) => p.sku === filter.sku) : undefined;
  if (!product) return none;
  // the products of the page say what each was called instead, not how often together
  const counts = { ...product, wrong_name: Object.values(product.called).reduce((sum, n) => sum + n, 0) };
  return { ...none, units: filter.kind ? ofKind(counts, filter.kind, 0) : product.of };
}

const num = (n: number) => n.toLocaleString("en-US");
const plural = (n: number, one: string) => `${n.toLocaleString("en-US")} ${one}${n === 1 ? "" : "s"}`;

const GROUPS: Record<string, string> = { back: "Back row", lower: "Lower shelf", front: "Front row", something_else: "Called something else" };

const KINDS = {
  lost: "missed or called something else",
  missed: "missed",
  wrong_name: "called something else",
  right: "right",
  hidden: "too hidden to name",
};

/** The window's title. It carries the button's number; what the list shows is used where the page has none. */
export function windowTitle(
  filter: PhotoFilter,
  shown: { units: number; places: number; photos: number },
  expected: Numbers,
  names: SkuNames,
  among: string[]
): string {
  const when = filter.day ? dayText(filter.day) : "";
  if (showsPhotos(filter)) {
    const photos = expected.photos ?? shown.photos;
    return when ? `${when}: ${plural(photos, "photo")}` : plural(photos, "labelled photo");
  }
  const units = Math.max(expected.units ?? shown.units, shown.units);
  // a number of places is only known when nothing is missing, or when the page says it
  const places = expected.places ?? (units === shown.units ? shown.places : null);
  let what: string;
  if (filter.group) {
    const own = filter.group.startsWith("all_day:") ? shortName(filter.group.slice("all_day:".length), names, among) : (GROUPS[filter.group] ?? filter.group);
    what = filter.group === "something_else" ? own : `${own}, missed`;
  } else {
    const kind = filter.kind ? KINDS[filter.kind] : "";
    const sku = filter.sku ? shortName(filter.sku, names, among) : "";
    what = sku ? [sku, kind].filter(Boolean).join(", ") : kind.charAt(0).toUpperCase() + kind.slice(1);
  }
  const at = places === null ? "" : ` at ${plural(places, "place")}`;
  return `${[what, when].filter(Boolean).join(", ")}: ${plural(units, "unit")}${at}`;
}

/** "Photos for 38 of these 50." when the list holds less than the button said. */
export function shortfallText(shown: number, expected: number | null, places?: { shown: number; expected: number | null }): string | null {
  if (expected === null || shown >= expected) return null;
  const at = places && places.expected !== null && places.shown < places.expected ? `, at ${num(places.shown)} of ${num(places.expected)} places` : "";
  return `Photos for ${num(shown)} of these ${num(expected)}${at === "" ? "" : ` units${at}`}.`;
}

export function footText(photo: ApiModelPhoto): string {
  const on = photo.labelled_on ? ` on ${dayText(photo.labelled_on)}` : "";
  const who = photo.labelled_by === "agent" ? `Labelled by an AI agent${on}, not rechecked.` : "Labelled by a person.";
  return `${clock(photo.taken_at)}, ${dayText(photo.day)}. ${who}`;
}

// --- answers kept for reopening -------------------------------------------------------------------------

/** A photo link lives 15 minutes: an answer is used again only while its links are young. */
export const LINKS_FRESH_MS = 600_000;

export function keptAnswers<T>(freshMs: number = LINKS_FRESH_MS, now: () => number = Date.now) {
  const held = new Map<string, { at: number; value: T }>();
  return {
    get(key: string): T | undefined {
      const entry = held.get(key);
      return entry && now() - entry.at < freshMs ? entry.value : undefined;
    },
    put(key: string, value: T): void {
      held.set(key, { at: now(), value });
    },
    drop(key: string): void {
      held.delete(key);
    },
  };
}

/** What an answer is kept by: what was asked, and every number of the page that its photos make up, so that new or
 * corrected labels are read anew. */
export function answerKey(query: PhotosQuery, page: Pick<ApiModelPage, "live_version" | "score" | "version_before" | "groups" | "days">): string {
  const { cameraId, version, from, to } = query;
  const live = version === page.live_version;
  const score = live ? page.score : version === page.version_before?.version ? page.version_before : null;
  const days = page.days.filter((d) => d.version === version && (!from || d.day >= from) && (!to || d.day <= to));
  return JSON.stringify([
    [cameraId, version, from, to],
    score && [score.right, score.missed, score.wrong_name, score.too_hidden_to_name, score.photos],
    live && page.groups?.map((g) => [g.key, g.lost, g.places]),
    days.map((d) => [d.day, d.right, d.missed, d.wrong_name, d.too_hidden_to_name, d.photos, d.photos_not_marked, d.by_product]),
  ]);
}
