// From where we look, for every part of the page and every window size.
// A view: target t, angle to the side (yaw) and from above (pitch), size s in pixels per 100 mm at the target, where the target sits in
// the window (cx, cy), and the lens (fov). The eye always stays at the same distance, so the perspective is the same in every window.
import { counterOf } from "./three/room.js";

const RAD = Math.PI / 180,
  clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const lens = (H, s, far) => (2 * Math.atan(H / 2 / (s * far))) / RAD;

// The same question as in css/phone.css.
export const isNarrow = () => matchMedia("(max-width: 760px), (max-width: 1000px) and (orientation: portrait)").matches;

// Where a point lies in the picture, in units of s, seen with this target, these angles and from this far.
function lies([x, y, z], { t, yaw, pitch, far }) {
  const a = yaw * RAD,
    b = pitch * RAD,
    dx = x - t[0],
    dy = y - t[1],
    dz = z - t[2],
    sa = Math.sin(a),
    ca = Math.cos(a),
    sb = Math.sin(b),
    cb = Math.cos(b);
  const k = far / (far - (dx * sa * cb + dy * sb + dz * ca * cb));
  return [(dx * ca - dz * sa) * k, (dx * sa * sb - dy * cb + dz * ca * sb) * k];
}
// The smallest frame round some points.
const round = (points, v) =>
  points.map((p) => lies(p, v)).reduce((b, [x, y]) => [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)], [9e9, 9e9, -9e9, -9e9]);

const HEAD = 7.75,
  BEHIND = -5.1; // the top of the walker's head over the shelf board, and how far behind the shelf the walker goes

// W, H: the picture; low: how much of its lower edge the numbers under the shelf cover (phones); column: the words beside it.
export function makeViews(W, H, L, column, low = 0) {
  const c = counterOf(L),
    top = L.floor,
    narrow = L.narrow,
    left = narrow ? 14 : column.right + clamp(W * 0.028, 22, 60),
    head = narrow ? 58 : 84;

  // the shelf, close by
  let s, shelf;
  if (narrow) {
    // in a low picture (windows under 700 px) everything stands 10 px lower, or the cardboard box slides under the wall switch. By the height of the picture, not of the window: that one changes when a telephone's address
    // bar goes away, and the shelf would jump. The still picture does the same (css/still.css)
    const h = H - low,
      down = H < 406 ? 10 : 0;
    s = Math.min(W / 6.5, h / 6.5);
    shelf = { t: [0, 0.6, 0], yaw: 9, pitch: 38, fov: lens(H, s, 40), s, cx: W * 0.5 + 0.27 * s, cy: h * 0.5 + down };
  } else {
    // it fills what the words leave free; its far end points at them, its near end may touch the edge of the window (css/still.css has the same sums)
    const x0 = column.right + clamp(W * 0.006, 4, 16);
    s = Math.min((W * 1.022 - x0) / 10.55, (H - 104) / 8.35);
    shelf = {
      t: [0, 0.6, 0],
      yaw: 13,
      pitch: 35,
      fov: lens(H, s, 44),
      s,
      cx: x0 + 5.27 * s + 0.6 * Math.max(0, W * 1.022 - x0 - 10.55 * s),
      cy: Math.min(H * 0.578, H - 4 * s),
    };
  }

  // the photo of the shop's camera (How it works): 16 to 9 and as large as the free part allows
  const fw = narrow ? Math.min(W - 40, (H - head - 14) * 1.28) : Math.min(W - column.left - left, (H - 190) * 1.78),
    fh = fw / (narrow ? 1.28 : 1.78);
  const finder = {
    x: narrow ? (W - fw) / 2 : left + (W - column.left - left - fw) / 2,
    y: narrow ? head + (H - head - fh) / 2 : (H - fh) / 2 + 10,
    w: fw,
    h: fh,
  };
  // somebody walks past behind the counter; the shelf runs out of the window at the right, so one only sees people from the waist up
  const b = { t: [0, 2.4, 0], yaw: 11, pitch: 13, far: 58 },
    g = round(
      [
        [0, HEAD, BEHIND],
        [0, top, c.z1],
      ],
      b,
    ),
    end = lies([L.board.w / 2, 0, 0], b)[0];
  const crown = narrow ? 70 : head;
  s = (H - crown - (narrow ? 26 : H * 0.075)) / (g[3] - g[1]);
  const people = { ...b, s, fov: lens(H, s, b.far), cx: W + (narrow ? 6 : 14) - end * s, cy: crown - g[1] * s };
  return { shelf, finder, people };
}
