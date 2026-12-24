// The marks of a reading: geometry and looks, no framework, no page. Used by the shelf, the photos of What changed and the small forms.
// All sizes in CSS pixels. A box is { x, y, w, h } round one unit as the camera sees it.

export const MARK = {
  line: 2, hair: 1, pad: 1.5, gap: 3, tag: 24, digit: 16, from: 7,                        // from: the corners come in from so many pixels outside
  day:   { mark: "#f0630f", hair: "rgb(255 255 255 / 0.94)", tag: "#c2511b", none: "#a01a24", page: "#e4e9e7", ink: "#17222c" },
  night: { mark: "#ff7a2b", hair: "rgb(16 27 47 / 0.72)",    tag: "#c2511b", none: "#b3242f", page: "#101b2f", ink: "#e9eff5" },
  first: { sweep: 850, write: 60, digit: 160, hold: 170, off: 140 },                      // the short first reading of a visit; milliseconds
  time:  { corners: 90, done: 160, hold: 90, fold: 200, travel: 400, open: 180, stay: 1000, off: 200 },   // milliseconds
};
const RAD = Math.PI / 180;

// The page's camera as a small sum: view = { t, yaw, pitch, fov, s, cx, cy }, H the height of the picture. Returns (x, y, z) -> [px, py].
export function projector(view, H) {
  const far = H / 2 / (view.s * Math.tan((view.fov * RAD) / 2)), a = view.yaw * RAD, b = view.pitch * RAD, sa = Math.sin(a), ca = Math.cos(a), sb = Math.sin(b), cb = Math.cos(b);
  return (x, y, z) => { const dx = x - view.t[0], dy = y - view.t[1], dz = z - view.t[2], k = far / (far - (dx * sa * cb + dy * sb + dz * ca * cb)); return [view.cx + (dx * ca - dz * sa) * k * view.s, view.cy + (dx * sa * sb - dy * cb + dz * ca * sb) * k * view.s]; };
}
// The box of a standing unit as the camera sees it; kind: "can", "tin" (low, round corners), "brick" (carton); p: its foot, turn: about the upright axis (radians; a can does not care).
const TIN = [[-0.032, 0], [0, 0.031], [0.027, 0.766], [0.016, 0.784]];                  // its foot, body, rolled seam, top: how far outside the body, at which height
export function boxOf(kind, p, turn, see) {
  let x0 = 9e9, y0 = 9e9, x1 = -9e9, y1 = -9e9; const add = (x, y, z) => { const [a, b] = see(x, y, z); x0 = Math.min(x0, a); x1 = Math.max(x1, a); y0 = Math.min(y0, b); y1 = Math.max(y1, b); };
  if (kind === "can") for (let k = 0; k < 24; k++) { const a = (k / 12) * Math.PI, c = Math.cos(a), s = Math.sin(a); add(p[0] + 0.372 * c, p[1], p[2] + 0.372 * s); add(p[0] + 0.392 * c, p[1] + 2.3, p[2] + 0.392 * s); }
  else if (kind === "tin") { const c = Math.cos(turn), s = Math.sin(turn); for (const [out, y] of TIN) for (let k = 0; k < 7; k++) { const a = (k / 12) * Math.PI, r = 0.177 + out, u = 0.2845 + r * Math.cos(a), v = 0.0685 + r * Math.sin(a); for (const i of [-u, u]) for (const j of [-v, v]) add(p[0] + i * c + j * s, p[1] + y, p[2] - i * s + j * c); } }
  else { const c = Math.cos(turn), s = Math.sin(turn); for (const u of [-0.25, 0.25]) for (const v of [-0.1925, 0.1925]) for (const y of [0, 1.24]) add(p[0] + u * c + v * s, p[1] + y, p[2] - u * s + v * c); }
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}
// Any upright block (the cardboard box, an empty place): middle of its foot, width, height, depth.
export function boxOfBlock([x, y, z], w, h, d, see) { let x0 = 9e9, y0 = 9e9, x1 = -9e9, y1 = -9e9; for (const u of [-w / 2, w / 2]) for (const v of [0, h]) for (const t of [-d / 2, d / 2]) { const [a, b] = see(x + u, y + v, z + t); x0 = Math.min(x0, a); x1 = Math.max(x1, a); y0 = Math.min(y0, b); y1 = Math.max(y1, b); } return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }; }

// The front of an upright block: what it hides of the things behind it. Its edges lean a little in the picture; the rectangle lies in the middle between their ends.
export function faceOfBlock([x, y, z], w, h, d, see) { const at = (i, j) => see(x + (i * w) / 2, y + j * h, z + d / 2), [a, b, c, e] = [at(-1, 0), at(-1, 1), at(1, 0), at(1, 1)], l = (a[0] + b[0]) / 2, t = (b[1] + e[1]) / 2; return { x: l, y: t, w: (c[0] + e[0]) / 2 - l, h: Math.max(a[1], c[1]) - t }; }
// An empty place: the bare pushers at the front of a zone of the layout, as one block. The four open corners stand round it. front: the front edge of the board (board.z + board.d / 2).
const PUSHER = { can: [0.5, 0.6], tin: [0.66, 0.46], brick: [0.37, 0.52] };                // width, height
export function boxOfEmpty(zone, front, see) { const [w, h] = PUSHER[zone.kind]; return boxOfBlock([zone.x, 0, front - 0.2], (zone.lanes - 1) * zone.pitch[0] + w + 0.08, h + 0.04, 0.06, see); }

// Who stands in front? The box whose lower edge lies lower in the picture. That needs no 3D, so it holds for a photo from a real shop as well.
export const byDepth = (a, b) => a.y + a.h - (b.y + b.h);
export const grow = (b, k) => ({ x: b.x - k, y: b.y - k, w: b.w + 2 * k, h: b.h + 2 * k });

// What is left of the stretch a..b on a line at `level` when the boxes in front are taken away.
function left(a, b, level, flat, front, gap) {
  let free = [[a, b]]; for (const f of front) {
    const [p, q, u, v] = flat ? [f.y, f.y + f.h, f.x, f.x + f.w] : [f.x, f.x + f.w, f.y, f.y + f.h]; if (level < p - gap || level > q + gap) continue;
    free = free.flatMap(([s, t]) => [[s, Math.min(t, u - gap)], [Math.max(s, v + gap), t]].filter(([m, n]) => n - m > 1.5));
  } return free.length && front.length ? free.filter(([m, n]) => n - m > Math.max(Math.min(6, (b - a) * 0.2), (b - a) * 0.12)) : free;                     // no stubs
}
// The outline of one unit as an SVG path. front: the boxes that stand before it (their lines and what is behind them stay clear, `gap` pixels);
// reach: how much of every half side is drawn, counted from the corners: 0.5 the four corners alone, 1 closed.
export function outline(box, front = [], reach = 1, gap = MARK.gap) {
  const { x, y, w, h } = box, X = x + w, Y = y + h, rx = (w / 2) * reach, ry = (h / 2) * reach, f = (n) => n.toFixed(1); let d = "";
  for (const [a, b, level, flat] of reach >= 1 ? [[x, X, y, 1], [x, X, Y, 1], [y, Y, x, 0], [y, Y, X, 0]] : [[x, x + rx, y, 1], [X - rx, X, y, 1], [x, x + rx, Y, 1], [X - rx, X, Y, 1], [y, y + ry, x, 0], [Y - ry, Y, x, 0], [y, y + ry, X, 0], [Y - ry, Y, X, 0]])
    for (const [s, t] of left(a, b, level, flat, front, gap)) d += flat ? `M${f(s)} ${f(level)}H${f(t)}` : `M${f(level)} ${f(s)}V${f(t)}`;
  return d;
}
// The outlines of many units at once: list = [{ box, reach, out }] -> one path. Nobody's line crosses anybody else's.
//   marked: every outline that is up at the moment (this list, and those of other products); solid: the front of the cardboard box (faceOfBlock), wherever it stands: no line runs over it, and a unit whose side
//   lies behind it is closed at its edge, because the outline goes round what one can see; bodies: boxes of units without an outline. They hide lines, too, but only where
//   they really stand in front: 7 px smaller on every side, so that a neighbour who overlaps by a hair does not cut an outline open.
//   (a plain list instead of the options means: marked. How it works uses that form.)
export function outlines(list, options = {}) {
  const { marked = list, bodies = [], solid = [], gap = MARK.gap } = Array.isArray(options) ? { marked: options } : options;
  const edge = (s, b) => byDepth(s, b) > 0 && s.x > b.x + 4 && s.x < b.x + b.w + MARK.pad && s.y < b.y + 4, seen = (b) => solid.reduce((q, s) => (edge(s, q) ? { ...q, w: s.x - MARK.pad - q.x } : q), b);
  return list.filter((u) => u.reach > 0).map((u) => outline(grow(seen(u.box), MARK.pad + (u.out || 0)), [...marked.filter((o) => o !== u && byDepth(o.box, u.box) > 0).map((o) => grow(o.box, MARK.pad)), ...bodies.filter((b) => byDepth(b, u.box) > 0).map((b) => grow(b, -7)), ...solid.filter((b) => byDepth(b, u.box) > 0 && !edge(b, u.box)).map((b) => grow(b, -1))], u.reach, Math.min(gap, Math.max(1, u.box.w * 0.06)))).join("");      // small boxes (a photo on the phone): a smaller gap, so that every unit keeps a line of its own
}

// The dashed line round the cardboard box (nobody can see what is under it). What stands to the right of its front stands before its side, because the camera looks from the right: it hides the line, too.
//   block: boxOfBlock of the box, face: faceOfBlock of the box, others: boxes of the units (grown by MARK.pad if they have an outline at the moment, 7 px smaller if not)
//   While it stands there, the outlines of the units behind the box end before it: give outlines() `solid: [besideDashes(block, face)]` instead of the face alone.
export const besideDashes = (block, face) => ({ x: block.x - 6, y: block.y - 6, w: face.x + face.w - block.x + 6, h: face.y + face.h - block.y + 6 });
export const dashed = (block, face, others = [], out = 0) => outline(grow(block, 3 + out), others.filter((b) => b.x + b.w / 2 > face.x + face.w), 1);

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const easeOut = (x) => 1 - (1 - clamp(x)) ** 3;
export const easeBoth = (x) => { x = clamp(x); return x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2; };
// One outline over time: t in ms since the line of light left the unit -> how far its corners reach, how far outside they still are, how strong it is (always 1 once it is there: over real print a paler line is too weak by day).
export function snap(t) { const c = MARK.time.corners; if (t < 0) return { reach: 0, out: 0, strong: 0 }; const k = clamp(t / c); return { reach: 0.5 + 0.5 * easeOut(k), out: MARK.from * (1 - easeOut(k)), strong: 1 }; }
