// The labelling page's picture view: the SVG viewBox over a camera frame. Pure geometry, no React or DOM,
// so Node can unit-test it. The next layer (the canvas component) draws whatever view these functions return.
import type { Box } from "./frame-geometry.ts";

export interface View {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Smallest view width in frame pixels. */
const MIN_W = 140;
/** Largest view width, as a multiple of the day view's width. */
const MAX_W_FACTOR = 2.5;
/** The day view's box is scaled about its centre by this much. */
const DAY_SCALE = 1.45;

/** Nearest-rank percentile (p in 0..1) of an ascending list: index round(p * (n - 1)). */
function percentile(sorted: number[], p: number): number {
  return sorted[Math.round(p * (sorted.length - 1))];
}

/** Widens the shorter side of a w x h box about the centre (cx, cy) until w / h equals aspect. */
function withAspect(cx: number, cy: number, w: number, h: number, aspect: number): View {
  if (w / h < aspect) w = h * aspect;
  else h = w / aspect;
  return { x: cx - w / 2, y: cy - h / 2, w, h };
}

/**
 * The default view for a day: the 3rd..97th percentile of the boxes' edges, scaled by 1.45 about its centre, then
 * widened to `aspect` (width / height of the drawing area). Not clamped to the frame, so the centre stays on the
 * shelf. No boxes gives the whole frame widened about its centre to `aspect`.
 */
export function dayView(boxes: Box[], frameW: number, frameH: number, aspect: number): View {
  if (boxes.length === 0) return withAspect(frameW / 2, frameH / 2, frameW, frameH, aspect);
  const asc = (a: number, b: number) => a - b;
  const lefts = boxes.map(([x]) => x).sort(asc);
  const tops = boxes.map(([, y]) => y).sort(asc);
  const rights = boxes.map(([x, , w]) => x + w).sort(asc);
  const bottoms = boxes.map(([, y, , h]) => y + h).sort(asc);
  const x0 = percentile(lefts, 0.03);
  const y0 = percentile(tops, 0.03);
  const x1 = percentile(rights, 0.97);
  const y1 = percentile(bottoms, 0.97);
  return withAspect((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * DAY_SCALE, (y1 - y0) * DAY_SCALE, aspect);
}

/**
 * Zooms about the frame point (px, py), which keeps its relative position in the view. factor < 1 zooms in.
 * The width is held between 140 and 2.5 x base.w; the aspect is unchanged.
 */
export function zoomAt(view: View, px: number, py: number, factor: number, base: View): View {
  const w = Math.min(Math.max(view.w * factor, MIN_W), MAX_W_FACTOR * base.w);
  const k = w / view.w;
  const h = view.h * k;
  const fx = (px - view.x) / view.w;
  const fy = (py - view.y) / view.h;
  return { x: px - fx * w, y: py - fy * h, w, h };
}

/** Moves the view by (dx, dy) frame pixels. */
export function pan(view: View, dx: number, dy: number): View {
  return { x: view.x + dx, y: view.y + dy, w: view.w, h: view.h };
}

/** The same view when the box lies wholly inside it; otherwise a view of the same size centred on the box. */
export function reveal(view: View, box: Box): View {
  const [bx, by, bw, bh] = box;
  const inside = bx >= view.x && by >= view.y && bx + bw <= view.x + view.w && by + bh <= view.y + view.h;
  if (inside) return view;
  return { x: bx + bw / 2 - view.w / 2, y: by + bh / 2 - view.h / 2, w: view.w, h: view.h };
}
