// The system's own sign on a camera photo: an outline round every unit counted, one tag with their number, and four open
// corners where the product was looked for and none stood. Pure geometry in frame pixels; a size on the screen comes in
// already divided by the scale of the picture.

import type { Box, Region } from "./frame-geometry";

/** Room round the units in a photo of a change, as a part of the largest unit. */
const ROOM = 0.6;

/** The part of the frame that shows the boxes at this width over height; the whole frame without boxes. */
export function photoRegion(boxes: Box[], frameW: number, frameH: number, aspect: number): Region {
  if (boxes.length === 0) return { x: 0, y: 0, w: frameW, h: frameH };
  const [x, y, bw, bh] = around(boxes);
  const room = Math.max(...boxes.flatMap(([, , w, h]) => [w, h])) * ROOM;
  // never closer than a sixth of the frame, never more than the frame holds
  const w = Math.min(Math.max(bw + 2 * room, (bh + 2 * room) * aspect, frameW / 6), frameW, frameH * aspect);
  const h = w / aspect;
  return {
    x: Math.min(Math.max(x + bw / 2 - w / 2, 0), frameW - w),
    y: Math.min(Math.max(y + bh / 2 - h / 2, 0), frameH - h),
    w,
    h,
  };
}

/** What a place of w by h shows round the middle of a part of the photo, or from its top on, as far as the photo goes. */
export function overlap(part: Region, w: number, h: number, photo: { w: number; h: number }, fromTop = false): Region {
  const x0 = Math.max(part.x + part.w / 2 - w / 2, 0);
  const top = fromTop ? part.y : part.y + part.h / 2 - h / 2;
  const y0 = Math.max(top, 0);
  return { x: x0, y: y0, w: Math.min(part.x + part.w / 2 + w / 2, photo.w) - x0, h: Math.min(top + h, photo.h) - y0 };
}

function around(boxes: Box[]): Box {
  const x = Math.min(...boxes.map((b) => b[0]));
  const y = Math.min(...boxes.map((b) => b[1]));
  return [x, y, Math.max(...boxes.map((b) => b[0] + b[2])) - x, Math.max(...boxes.map((b) => b[1] + b[3])) - y];
}

type Span = [from: number, to: number];

/** What is left of a line once the spans are taken out. */
function without(line: Span, spans: Span[]): Span[] {
  return spans.reduce<Span[]>(
    (left, [a, b]) => left.flatMap(([from, to]) => ([[from, Math.min(to, a)], [Math.max(from, b), to]] as Span[]).filter(([p, q]) => q - p > 0.01)),
    [line]
  );
}

/** One path for each box, `grow` wider than the unit. A box in front hides the lines of those behind it and stays `clear`
 * of them, so no two lines cross. In front is the box whose lower edge lies lower in the picture. */
export function outlinePaths(boxes: Box[], grow: number, clear: number): string[] {
  const wide = boxes.map(([x, y, w, h]) => ({ x0: x - grow, y0: y - grow, x1: x + w + grow, y1: y + h + grow }));
  return wide.map((b, i) => {
    const front = wide
      .filter((f, j) => f.y1 > b.y1 || (f.y1 === b.y1 && j > i))
      .map((f) => ({ x0: f.x0 - clear, y0: f.y0 - clear, x1: f.x1 + clear, y1: f.y1 + clear }));
    const across = (y: number) => without([b.x0, b.x1], front.filter((f) => y > f.y0 && y < f.y1).map((f) => [f.x0, f.x1])).map(([p, q]) => `M${p} ${y}H${q}`);
    const down = (x: number) => without([b.y0, b.y1], front.filter((f) => x > f.x0 && x < f.x1).map((f) => [f.y0, f.y1])).map(([p, q]) => `M${x} ${p}V${q}`);
    const lines = [...across(b.y0), ...down(b.x1), ...across(b.y1), ...down(b.x0)];
    // wholly behind another one: it was counted, so it is drawn
    return lines.length ? lines.join("") : `M${b.x0} ${b.y0}H${b.x1}V${b.y1}H${b.x0}Z`;
  });
}

/** Four open corners round each place where the units of the other photo stood; units that touch are one place. */
export function cornerPaths(boxes: Box[], grow: number): { paths: string[]; places: Box[] } {
  const touch = (a: Box, b: Box) => a[0] <= b[0] + b[2] && b[0] <= a[0] + a[2] && a[1] <= b[1] + b[3] && b[1] <= a[1] + a[3];
  const places = boxes.reduce<Box[]>((found, box) => {
    let place = box;
    let rest = found;
    for (let near = rest.filter((p) => touch(p, place)); near.length; near = rest.filter((p) => touch(p, place))) {
      rest = rest.filter((p) => !near.includes(p));
      place = around([place, ...near]);
    }
    return [...rest, place];
  }, []);
  const paths = places.map(([x, y, w, h]) => {
    const [x0, y0, x1, y1] = [x - grow, y - grow, x + w + grow, y + h + grow];
    const arm = Math.min(x1 - x0, y1 - y0) / 4;
    return `M${x0} ${y0 + arm}V${y0}H${x0 + arm}M${x1 - arm} ${y0}H${x1}V${y0 + arm}M${x1} ${y1 - arm}V${y1}H${x1 - arm}M${x0 + arm} ${y1}H${x0}V${y1 - arm}`;
  });
  return { paths, places };
}

/** The upper left corner of the tag: it stands on the outline of the unit that is highest in the picture; where the
 * picture ends above that unit, beside it. It covers no unit it counts, unless there is no room at all. */
export function tagPlace(boxes: Box[], view: Region, w: number, h: number, grow: number): { x: number; y: number } {
  const [bx, by, bw] = boxes.reduce((top, b) => (b[1] < top[1] ? b : top));
  const inX = (x: number) => Math.min(Math.max(x, view.x), view.x + view.w - w);
  if (by - grow - h >= view.y) return { x: inX(bx - grow), y: by - grow - h };
  const y = Math.max(by - grow, view.y);
  return { x: bx - grow - w >= view.x ? bx - grow - w : inX(bx + bw + grow), y };
}
