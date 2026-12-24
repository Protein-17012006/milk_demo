// The day book of one figure: a point for every day (or hour) that was measured, a line only between neighbours that
// both were, and the stretches nobody measured. Places are shares of the drawing, so it fits any width.

export interface LedgerRow {
  label: string;
  value: number | null;
}

export interface LedgerPoint extends LedgerRow {
  /** 0 at the left, 1 at the right: the middle of the day's own column. */
  x: number;
  /** 0 on the line at the foot, 1 at the top; null when nobody measured. */
  y: number | null;
  /** Its number is written under it: a low point, where the line would run through words above it. */
  below: boolean;
}

export interface LedgerGap {
  from: number;
  to: number;
  /** Left and right edge of the stretch. */
  x0: number;
  x1: number;
}

export interface Ledger {
  points: LedgerPoint[];
  /** The value at the top of the drawing. */
  top: number;
  /** Runs of measured neighbours, two or more. */
  lines: LedgerPoint[][];
  gaps: LedgerGap[];
  /** The points that say their value where there is no room for all: the last, the lowest and the highest. */
  told: number[];
}

/** The first round number at or over a value: 7 → 8, 19 → 20, 143 → 150. */
export function roundTop(max: number): number {
  if (!(max > 0)) return 1;
  const ten = 10 ** Math.floor(Math.log10(max));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((s) => s * ten >= max && (ten >= 10 || Number.isInteger(s * ten)));
  return (step ?? 10) * ten;
}

export function dayLedger(rows: LedgerRow[], unit?: string): Ledger {
  const n = rows.length;
  const values = rows.flatMap((r) => (r.value === null ? [] : [r.value]));
  const top = unit === "%" ? 100 : roundTop(Math.max(0, ...values));
  const points = rows.map((r, i) => ({ ...r, x: (i + 0.5) / n, y: r.value === null ? null : r.value / top, below: isDip(rows, i, top) }));

  const lines: LedgerPoint[][] = [];
  const gaps: LedgerGap[] = [];
  for (let i = 0; i < n; ) {
    const measured = points[i].value !== null;
    let end = i;
    while (end + 1 < n && (points[end + 1].value !== null) === measured) end++;
    if (!measured) gaps.push({ from: i, to: end, x0: i / n, x1: (end + 1) / n });
    else if (end > i) lines.push(points.slice(i, end + 1));
    i = end + 1;
  }
  return { points, top, lines, gaps, told: tell(points) };
}

/** Clearly lower than a measured neighbour and not higher than the other, and far enough from the foot for words under it. */
function isDip(rows: LedgerRow[], i: number, top: number): boolean {
  const value = rows[i].value;
  if (value === null || value / top < 0.2) return false;
  const beside = [rows[i - 1]?.value, rows[i + 1]?.value].filter((v) => v != null);
  return beside.some((v) => v - value > top / 10) && beside.every((v) => v >= value);
}

function tell(points: LedgerPoint[]): number[] {
  const measured = points.flatMap((p, i) => (p.value === null ? [] : [{ i, value: p.value }]));
  if (measured.length === 0) return [];
  const last = measured[measured.length - 1];
  const low = measured.reduce((a, b) => (b.value < a.value ? b : a));
  const high = measured.reduce((a, b) => (b.value > a.value ? b : a));
  const apart = points.length / 7; // two values closer than this would lie on each other on a phone
  const told: number[] = [];
  for (const { i } of [last, low, high]) if (told.every((t) => Math.abs(t - i) >= apart)) told.push(i);
  return told.sort((a, b) => a - b);
}

/** Every how many columns the day is written under the line, which has half the page: 1 for two weeks, 3 for the hours of
 * today, 14 for 90 days. */
export const dayStep = (n: number): number => (n <= 14 ? 1 : n <= 31 ? 3 : 14);
