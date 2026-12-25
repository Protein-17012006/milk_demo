// The sums behind the Model page's drawings: the right, missed and wrong bar, the line of units per hour, and the marks on
// a photo. The components in components/model only draw what these give.

// --- the bar ------------------------------------------------------------------------------------------

export interface BarPart {
  kind: "right" | "missed" | "wrong";
  value: number;
}

export function barParts(right: number, missed: number, wrong: number): BarPart[] {
  const parts: BarPart[] = [{ kind: "right", value: right }, { kind: "missed", value: missed }, { kind: "wrong", value: wrong }];
  return parts.filter((p) => p.value > 0);
}

/** label: what the numbers are of, "Of 100 units". */
export const barLabel = (label: string, right: number, missed: number, wrong: number): string =>
  `${label}: ${right} right, ${missed} missed, ${wrong} called something else`;

// --- units per hour -----------------------------------------------------------------------------------

/** The hours the line of a day shows, first and last, and the top of its scale: the same for every day. */
export const DAY_HOURS = [6, 21] as const;
export const UNIT_SCALE = 25;

export interface LinePoint {
  /** "6:00", or a check's "06:55". */
  at: string;
  /** null: the shelf was not in the photo, or nothing was read. */
  value: number | null;
  /** Nothing was sent for it: not the same as a photo without the shelf. */
  none?: boolean;
}

export function hourPoints(unitsByHour: Record<string, number | null>): LinePoint[] {
  return Array.from({ length: DAY_HOURS[1] - DAY_HOURS[0] + 1 }, (_, i) => {
    const hour = DAY_HOURS[0] + i;
    const [at, value] = [`${hour}:00`, unitsByHour[String(hour)]];
    return value === undefined ? { at, value: null, none: true } : { at, value };
  });
}

/** A day's five-minute readings, as the API sends them for the days of a question. */
export const checkPoints = (readings: [string, number | null][]): LinePoint[] => readings.map(([at, value]) => ({ at, value }));

const round = (n: number) => Math.round(n * 100) / 100;

/** SVG paths in a box of 100 by 100, one piece for each run of known points; every point has an equal slot. */
export function linePaths(points: LinePoint[], top: number = UNIT_SCALE): { line: string[]; area: string[] } {
  const slot = 100 / points.length;
  const y = (v: number) => round(100 - (Math.min(v, top) * 100) / top);
  const runs: [number, number][][] = [[]];
  points.forEach((p, i) => {
    if (p.value === null) runs.push([]);
    else runs[runs.length - 1].push([i, y(p.value)]);
  });
  const pieces = runs
    .filter((run) => run.length > 0)
    .map((run) => {
      const [first, last] = [run[0], run[run.length - 1]];
      const xy: [number, number][] = [
        [round(first[0] * slot), first[1]],
        ...run.map(([i, at]): [number, number] => [round((i + 0.5) * slot), at]),
        [round((last[0] + 1) * slot), last[1]],
      ];
      return { from: xy[0][0], to: xy[xy.length - 1][0], d: xy.map(([x, at]) => `${x} ${at}`).join(" L") };
    });
  return {
    line: pieces.map((p) => `M${p.d}`),
    area: pieces.map((p) => `M${p.from} 100 L${p.d} L${p.to} 100 Z`),
  };
}

/** Where the numbers of the first and last known point stand, in percent: x from the left, y from the bottom. */
export function endLabels(points: LinePoint[], top: number): { x: number; y: number; text: string }[] {
  const known = points.map((p, i) => ({ i, value: p.value })).filter((p) => p.value !== null) as { i: number; value: number }[];
  if (known.length === 0) return [];
  const ends = known.length === 1 ? [known[0]] : [known[0], known[known.length - 1]];
  return ends.map((p) => ({ x: round(((p.i + 0.5) * 100) / points.length), y: round((Math.min(p.value, top) * 100) / top), text: String(p.value) }));
}

export const pointText = (point: LinePoint, one = "unit per photo", many = "units per photo"): string =>
  point.value === null ? (point.none ? "no reading" : "shelf not in the photo") : `${point.value} ${point.value === 1 ? one : many}`;

/** The line in words, for who cannot see it. name: "Units per photo, 18 Dec"; each: what one point is. */
export function lineSummary(name: string, points: LinePoint[], each: "hour" | "reading" = "hour"): string {
  const known = points.filter((p) => p.value !== null);
  if (known.length === 0) return `${name}: not known for any ${each}.`;
  const [first, last] = [known[0], known[known.length - 1]];
  return `${name}: from ${first.value} at ${first.at} to ${last.value} at ${last.at}. Arrow keys read each ${each}.`;
}

/** Where an arrow key goes: the next point, or the first or last one when none is picked. */
export function stepPoint(current: number | null, by: -1 | 1, count: number): number {
  if (current === null) return by === 1 ? 0 : count - 1;
  return Math.min(Math.max(current + by, 0), count - 1);
}

// --- marks on a photo ---------------------------------------------------------------------------------

export type MarkResult = "right" | "missed" | "wrong_name" | "hidden" | "not_judged";

/** One unit on a photo, in frame pixels. sku: what it is; said: what the model called it. */
export interface Mark {
  x: number;
  y: number;
  result: MarkResult;
  sku?: string | null;
  said?: string | null;
}

export interface Spot {
  x: number;
  y: number;
}

export interface Crop extends Spot {
  w: number;
  h: number;
}

/**
 * The part of a photo to show: around the spots with a margin, at least `size` frame pixels wide, of the shape `ratio`
 * (width over height), kept inside the frame. Without spots the whole photo.
 */
export function cropRegion(spots: Spot[] | undefined, frame: { w: number; h: number }, { size = 240, ratio = 1 } = {}): Crop {
  if (!spots || spots.length === 0) return { x: 0, y: 0, w: frame.w, h: frame.h };
  const xs = spots.map((s) => s.x);
  const ys = spots.map((s) => s.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const margin = size / 8;
  const wide = Math.max(size, x1 - x0 + 2 * margin, (y1 - y0 + 2 * margin) * ratio);
  const w = Math.min(wide, frame.w, frame.h * ratio);
  const h = w / ratio;
  const inside = (middle: number, long: number, whole: number) => Math.min(Math.max(middle - long / 2, 0), whole - long);
  return { x: inside((x0 + x1) / 2, w, frame.w), y: inside((y0 + y1) / 2, h, frame.h), w, h };
}

export const inCrop = (spot: Spot, crop: Crop): boolean =>
  spot.x >= crop.x && spot.x <= crop.x + crop.w && spot.y >= crop.y && spot.y <= crop.y + crop.h;

export function markText(mark: Mark, names: Record<string, string>): string {
  const name = (sku: string | null | undefined) => (sku ? (names[sku] ?? sku) : "a product not known");
  switch (mark.result) {
    case "right":
      return `Right: ${name(mark.sku)}`;
    case "missed":
      return `Missed: ${name(mark.sku)}`;
    case "wrong_name":
      return `Called something else: ${name(mark.sku)}, called ${name(mark.said)}`;
    case "hidden":
      return "Too hidden to name";
    default:
      return "Not judged";
  }
}

/** How many marks of each kind the photo has, and how many of them the crop leaves out. */
export function legendCounts(marks: Mark[], crop: Crop): Record<MarkResult | "outside", number> {
  const counts = { right: 0, missed: 0, wrong_name: 0, hidden: 0, not_judged: 0, outside: 0 };
  for (const mark of marks) {
    counts[mark.result] += 1;
    if (!inCrop(mark, crop)) counts.outside += 1;
  }
  return counts;
}

/** The index of the spot nearest to a press, within reach; null when none is. */
export function nearestMark(spots: Spot[], press: Spot, reach: number): number | null {
  let found: number | null = null;
  let best = reach;
  spots.forEach((s, i) => {
    const far = Math.hypot(s.x - press.x, s.y - press.y);
    if (far <= best) [found, best] = [i, far];
  });
  return found;
}
