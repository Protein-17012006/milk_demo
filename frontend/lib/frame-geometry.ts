// Zoom region for the frame viewer: boxes in a 2560×1440 store frame are tiny, so the viewer opens on
// the area around them. Pure and dependency-free so Node can unit-test it.

/** [x, y, width, height] in frame pixels, as the CV Output bounding_box column. */
export type Box = [number, number, number, number];

export interface Region {
  x: number;
  y: number;
  w: number;
  h: number;
}

/**
 * The union of the boxes, grown on every side by the largest box side, at least 1/6 of the frame wide,
 * widened to the frame's aspect ratio around its centre and kept inside the frame.
 * No boxes, or a region as large as the frame, gives the full frame. close: for the card of one product, with a third
 * of that margin and down to 1/10 of the frame, so its few units fill the picture.
 */
export function focusRegion(boxes: Box[], frameW: number, frameH: number, close = false): Region {
  const full = { x: 0, y: 0, w: frameW, h: frameH };
  if (boxes.length === 0) return full;

  const margin = Math.max(...boxes.map(([, , w, h]) => Math.max(w, h))) / (close ? 3 : 1);
  const x0 = Math.min(...boxes.map(([x]) => x)) - margin;
  const y0 = Math.min(...boxes.map(([, y]) => y)) - margin;
  const x1 = Math.max(...boxes.map(([x, , w]) => x + w)) + margin;
  const y1 = Math.max(...boxes.map(([, y, , h]) => y + h)) + margin;
  const cx = (x0 + x1) / 2;
  const cy = (y0 + y1) / 2;

  const aspect = frameW / frameH;
  let w = Math.max(x1 - x0, frameW / (close ? 10 : 6));
  let h = y1 - y0;
  if (w / h > aspect) h = w / aspect;
  else w = h * aspect;
  if (w >= frameW || h >= frameH) return full;

  const x = Math.min(Math.max(cx - w / 2, 0), frameW - w);
  const y = Math.min(Math.max(cy - h / 2, 0), frameH - h);
  return { x, y, w, h };
}

/** Each side of a close-up is at least this many frame pixels, so a tiny box still shows what is around it. */
const CLOSE_UP_MIN = 80;

/**
 * The labeller's close-up of one box: the box grown by a fifth of its longer side at each side and by a tenth of it
 * above and below, each side of the result at least CLOSE_UP_MIN around the box's centre, kept inside the frame (moved
 * in from an edge; a side longer than the frame is cut to it). Spec 2026-11-28-blind-flavour-labels-design, 4.8, with
 * less above and below: the picture is wide and low, so its height decides how close a standing can looks.
 */
export function closeUpRegion([bx, by, bw, bh]: Box, frameW: number, frameH: number): Region {
  const long = Math.max(bw, bh);
  const w = Math.min(Math.max(bw + (2 * long) / 5, CLOSE_UP_MIN), frameW);
  const h = Math.min(Math.max(bh + long / 5, CLOSE_UP_MIN), frameH);
  const x = Math.min(Math.max(bx + bw / 2 - w / 2, 0), frameW - w);
  const y = Math.min(Math.max(by + bh / 2 - h / 2, 0), frameH - h);
  return { x, y, w, h };
}
