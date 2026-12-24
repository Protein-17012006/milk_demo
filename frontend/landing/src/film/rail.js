// The rail of "How it works". One number P says where we are: 0 the first screen, 1 the room, 2 the picture of the shop's camera, 3 the telephone.
// The scroll sets where P has to go, the clock takes it there (class Rail), and everything on the picture is a function of P. No other state, so it
// can be stopped, turned round or left out anywhere. Plain sums, no library: the page and the models in Blender take their numbers from here.
// Places as on the page: x right, y up, z to the visitor, one unit is 100 mm. A view: t, yaw, pitch, fov, s (pixels per unit at t), cx, cy.
import { pageOf } from "./phone-page.js"; // where things stand on the telephone's page (one page for How it works and the closing)
const RAD = Math.PI / 180;
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k, even = (a, b, k) => Math.exp(mix(Math.log(a), Math.log(b), k));
export const smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); }, soft = (x) => { x = clamp(x); return x * x * x * (x * (6 * x - 15) + 10); }, part = (x, a, b) => clamp((x - a) / (b - a));
const add = (a, b, k = 1) => a.map((v, i) => v + b[i] * k), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], lerp = (a, b, k) => a.map((v, i) => mix(v, b[i], k));

// ---- looking: the same sums as Stage.look on the page
export function axes(yaw, pitch) { const y = yaw * RAD, p = pitch * RAD, b = [Math.sin(y) * Math.cos(p), Math.sin(p), Math.cos(y) * Math.cos(p)], r = [Math.cos(y), 0, -Math.sin(y)]; return { b, r, u: [b[1] * r[2] - b[2] * r[1], b[2] * r[0] - b[0] * r[2], b[0] * r[1] - b[1] * r[0]] }; }
export const farOf = (v, H) => H / 2 / (v.s * Math.tan((v.fov * RAD) / 2)), eyeOf = (v, H) => add(v.t, axes(v.yaw, v.pitch).b, farOf(v, H));
export function project(v, P, H) { const a = axes(v.yaw, v.pitch), f = farOf(v, H), d = add(P, v.t, -1), k = f / (f - dot(d, a.b)); return [v.cx + dot(d, a.r) * v.s * k, v.cy - dot(d, a.u) * v.s * k, k * v.s]; }
export function between(a, b, k, H) { const s = even(a.s, b.s, k), f = even(farOf(a, H), farOf(b, H), k); return { t: lerp(a.t, b.t, k), yaw: mix(a.yaw, b.yaw, k), pitch: mix(a.pitch, b.pitch, k), fov: (2 * Math.atan(H / 2 / (s * f))) / RAD, s, cx: mix(a.cx, b.cx, k), cy: mix(a.cy, b.cy, k) }; }
// A view from an eye, turned so that one thing stands at a wished place of the window.
export function from(at, yaw, pitch, fov, thing, where, H) { const b = axes(yaw, pitch).b, f = Math.hypot(...add(at, thing, -1)), v = { t: add(at, b, -f), yaw, pitch, fov, s: H / 2 / (f * Math.tan((fov * RAD) / 2)), cx: 0, cy: 0 }, q = project(v, thing, H); v.cx = where[0] - q[0]; v.cy = where[1] - q[1]; return v; }
// Finds the numbers that bring the rests to nothing (Gauss-Newton, a few turns; done once per window size).
function solve(x, rest) { for (let n = 0; n < 40; n++) { const r = rest(x), J = x.map((v, i) => { const h = Math.max(1e-4, Math.abs(v) * 1e-4), y = [...x]; y[i] += h; return rest(y).map((q, k) => (q - r[k]) / h); }), N = x.length, M = Array.from({ length: N }, (_, i) => [...x.map((_, j) => J[i].reduce((s, q, k) => s + q * J[j][k], i === j ? 1e-6 : 0)), -J[i].reduce((s, q, k) => s + q * r[k], 0)]); for (let i = 0; i < N; i++) { let p = i; for (let k = i + 1; k < N; k++) if (Math.abs(M[k][i]) > Math.abs(M[p][i])) p = k; [M[i], M[p]] = [M[p], M[i]]; for (let k = 0; k < N; k++) if (k !== i) { const f = M[k][i] / M[i][i]; for (let j = i; j <= N; j++) M[k][j] -= f * M[i][j]; } } x = x.map((v, i) => v + 0.7 * (M[i][N] / M[i][i])); } return x; }

// ---- the shop's camera: where its glass hangs, where it looks, what fits into its picture
export const EYE = { yaw: 13, pitch: 36, far: 16 }, GLASS = 0.6;
export const DOME = add([0, 0.6, 0], axes(EYE.yaw, EYE.pitch).b, EYE.far);
const LOOK = { wide: { yaw: 13, pitch: 36.3, field: 12.5, aspect: 1.78 }, narrow: { yaw: 13, pitch: 33.4, field: 8.7, aspect: 1.28 } };

// ---- everything that depends on the size of the window. shelf: the page's first view; column: right end of the words; photo: the picture's box; floor: height of the counter
export function measure({ W, H, narrow, shelf, column, photo, floor }) {
  const L = LOOK[narrow ? "narrow" : "wide"], A = axes(L.yaw, L.pitch), t = add(DOME, A.b, -EYE.far), size = { w: photo.w, h: photo.w / L.aspect }, rect = { ...photo, h: size.h, y: photo.y + (photo.h - size.h) / 2 };
  const shot = { t, yaw: L.yaw, pitch: L.pitch, fov: (2 * Math.atan(size.h / 2 / ((photo.w / L.field) * EYE.far))) / RAD, s: photo.w / L.field, cx: size.w / 2, cy: size.h / 2 };
  // the picture's own plane, brought so near that its lower edge stands on the counter: four places in the room that lie exactly in the corners of the picture
  const half = [L.field / 2, L.field / 2 / L.aspect], plane = (f) => { const c = add(DOME, A.b, -f), at = (a, b) => add(add(c, A.r, (a * half[0] * f) / EYE.far), A.u, (b * half[1] * f) / EYE.far); return { TL: at(-1, 1), TR: at(1, 1), BR: at(1, -1), BL: at(-1, -1), c, r: A.r, u: A.u, k: f / EYE.far }; };
  let f = 14; for (let i = 0; i < 30; i++) f += (plane(f).BL[1] - floor - 0.02) * 0.8; const field = plane(f);
  // the room: over the shoulder of the shop's camera. Wished: where the glass hangs, how large it is, and that the lower right corner of the field stays inside
  const wish = narrow ? { x: photo.x + 0.27 * photo.w, y: 0.3 * H, s: 0.2 * H, right: W - 18, low: H - 12, fov: 38 } : { x: photo.x + 0.215 * photo.w, y: 0.232 * H, s: 0.222 * H, right: W - 0.058 * W, low: H * 0.962, fov: 37 };
  const V = (x) => ({ t: [0, 1, 1.4], yaw: x[0], pitch: x[1], fov: wish.fov, s: x[2], cx: x[3], cy: x[4] });
  const rest = (q) => { const v = V(q), d = project(v, DOME, H), b = project(v, field.BR, H); return [(d[0] - wish.x) / 10, (d[1] - wish.y) / 10, (d[2] - wish.s) / 4, (b[0] - wish.right) / 10, (b[1] - wish.low) / 10]; };
  // On tablets the upper right corner would leave the window, or the left ones would go behind the words: then the lower right one gives way until all four are free
  let x = [26, 28, H / 13, W * 0.71, H * 0.72], room;
  for (let turn = 0; turn < 5; turn++) {
    x = solve(x, rest); room = V(x);
    const at = ["TL", "TR", "BR", "BL"].map((n) => project(room, field[n], H)[0]), over = Math.max(...at) - (W - 10), under = narrow ? 0 : column + 12 - Math.min(...at);
    if (over > 0.5) wish.right -= over; else if (under > 0.5 && over < -0.5) wish.right += Math.min(under, -over); else break;
  }
  return { W, H, narrow, column, shelf, room, photo: rect, shot, field, floor, page: pageOf(L.aspect) };
}

// ---- 0 to 1: a step back. The counter becomes a piece of furniture on the way, the shop's camera comes into the picture from above.
// lift: how much higher than its place it hangs on the way. It is chosen so that the lower end of its glass comes in at the upper edge of the window and goes down to its place in one soft movement.
export function stepBack(M, k) {
  k = clamp(k); const view = between(M.shelf, M.room, soft(k), M.H), low = (v, up) => project(v, [DOME[0], DOME[1] - GLASS + up, DOME[2]], M.H)[1], want = mix(-30, low(M.room, 0), soft(part(k, 0.40, 1)));
  let a = 0, b = 24; if (k >= 1) b = 0; else if (k < 0.40) a = 24; else for (let i = 0; i < 22; i++) { const m = (a + b) / 2; if (low(view, m) < want) b = m; else a = m; } return { view, room: smooth(part(k, 0.12, 0.8)), lift: (a + b) / 2 };
}
// ---- 1 to 2: into the glass. The eye flies a straight way, a little down, and looks up, until it is just below the glass, which is then as wide as the picture and hangs from the
// picture's upper edge: a half disc in a frame of 16 to 9. Then the round edge of the glass becomes the edge of the picture. Nothing ever comes behind the words.
const LEVEL = { yaw: 24, pitch: -3.5, fov: 30, wide: 0.487 };
export function intoGlass(M, k) {
  const e = soft(part(k, 0, 0.82)), H = M.H, q = M.photo, d = project(M.room, DOME, H), s = (q.w * LEVEL.wide) / GLASS, end = [q.x + q.w / 2, q.y - 0.012 * q.w];
  const near = H / 2 / (s * Math.tan((LEVEL.fov * RAD) / 2)), a = eyeOf(M.room, H), g = add(DOME, axes(LEVEL.yaw, LEVEL.pitch).b, near), all = Math.hypot(...add(a, DOME, -1)), way = (1 / mix(1 / all, 1 / near, e) - near) / (all - near); // the glass grows evenly, not the way
  return from(lerp(g, a, way), mix(M.room.yaw, LEVEL.yaw, e), mix(M.room.pitch, LEVEL.pitch, e), mix(M.room.fov, LEVEL.fov, e), DOME, [mix(d[0], end[0], e), mix(d[1], end[1], e)], H);
}
// The picture in the glass: where it lies, how much it is bent, how bright it is. It opens inside the glass until it fills it (open 1); edge 0: the glass is its outline, 1: its own straight edge.
export function inGlass(M, k) {
  const d = project(intoGlass(M, k), DOME, M.H), R = d[2] * GLASS, q = M.photo, open = soft(part(k, 0.26, 0.80)), w = mix(0.62 * R, q.w, open), h = (w * q.h) / q.w;
  return { x: mix(d[0], q.x + q.w / 2, open) - w / 2, y: mix(d[1] + 0.5 * R, q.y + q.h / 2, open) - h / 2, w, h, open, light: smooth(part(k, 0.22, 0.78)), bend: mix(1.5, BEND, smooth(part(k, 0.34, 0.92))), round: 1 - smooth(part(k, 0.44, 0.80)), edge: smooth(part(k, 0.74, 0.95)), alone: smooth(part(k, 0.82, 0.97)), R, dome: d };
}
export const BEND = 0.16;
// The lens: from a place in the picture to the place of the straight picture it shows (0..1 both, corner stays corner), and back.
export function lens(u, v, aspect, k = BEND) { const x = (u - 0.5) * aspect, y = v - 0.5, m = (aspect * aspect + 1) / 4, f = (1 + (k * (x * x + y * y)) / m) / (1 + k); return [0.5 + (x * f) / aspect, 0.5 + y * f]; }
export function unlens(u, v, aspect, k = BEND) { let a = u, b = v; for (let i = 0; i < 12; i++) { const q = lens(a, b, aspect, k); a += u - q[0]; b += v - q[1]; } return [a, b]; }

// ---- the clock: from wherever P is, with the speed it has, to where it has to go. Speed and push are even at both ends (a curve of the fifth degree), so turning round never jerks.
const TIME = [900, 1080, 950];
export class Rail {
  constructor(p = 0) { this.p = p; this.to = p; this.c = null; this.t0 = 0; this.T = 0; }
  go(to, now) { if (to === this.to) return; const { p, v, a } = this.at(now); this.to = to; let T = 0; for (let k = 0; k < TIME.length; k++) T += TIME[k] * Math.max(0, Math.min(k + 1, Math.max(p, to)) - Math.max(k, Math.min(p, to))); T = Math.max(380, T > 1300 ? 1300 + (T - 1300) * 0.25 : T) / 1000; const d = to - p, c = [p, v, a / 2, (10 * d - 6 * v * T - 1.5 * a * T * T) / T ** 3, (-15 * d + 8 * v * T + 1.5 * a * T * T) / T ** 4, (6 * d - 3 * v * T - 0.5 * a * T * T) / T ** 5]; Object.assign(this, { c, T, t0: now }); }
  at(now) { const t = (now - this.t0) / 1000, c = this.c; if (!c || t >= this.T) return { p: this.to, v: 0, a: 0, done: true }; return { p: ((((c[5] * t + c[4]) * t + c[3]) * t + c[2]) * t + c[1]) * t + c[0], v: (((5 * c[5] * t + 4 * c[4]) * t + 3 * c[3]) * t + 2 * c[2]) * t + c[1], a: ((20 * c[5] * t + 12 * c[4]) * t + 6 * c[3]) * t + 2 * c[2], done: false }; }
}

// ---- 2 to 3: the telephone. It lies on the kitchen table at the origin; one pixel of its page (390 x 858) is PX units.
export const PHONE = { w: 0.735, l: 1.535, t: 0.078, g: 0.034, turn: -10, W: 390, H: 858 }, PX = (PHONE.w - 2 * PHONE.g) / PHONE.W;
export function onPhone(M, u, v, up = PHONE.t + 0.0022) { const a = PHONE.turn * RAD, x = (u - PHONE.W / 2) * PX, y = (PHONE.H / 2 - v) * PX; return [x * Math.cos(a) - y * Math.sin(a), M.floor + up, -x * Math.sin(a) - y * Math.cos(a)]; }
const DESK = { wide: { yaw: 0, pitch: 57, fov: 24, tall: 0.71, x: 0.385, y: 0.525 }, narrow: { yaw: 0, pitch: 50, fov: 24, tall: 0.97, x: 0.475, y: 0.695 }, tablet: { yaw: 0, pitch: 60, fov: 24, tall: 0.81, x: 0.5, y: 0.472 } }; // on a tablet held upright the whole telephone is in sight
export function overPhone(M, k) {
  const p = M.page.photo, D = DESK[!M.narrow ? "wide" : M.W < 600 ? "narrow" : "tablet"], q = M.photo, a = { t: onPhone(M, p.x + p.w / 2, p.y + p.h / 2), yaw: PHONE.turn, pitch: 89.99, fov: D.fov, s: q.w / (p.w * PX), cx: q.x + q.w / 2, cy: q.y + q.h / 2 };
  const b = { t: onPhone(M, PHONE.W / 2, PHONE.H / 2), yaw: D.yaw, pitch: D.pitch, fov: D.fov, s: (D.tall * M.H) / (PHONE.l * Math.sin(D.pitch * RAD)), cx: M.column + (M.W - M.column) * D.x, cy: D.y * M.H }; if (!M.narrow) b.cx += Math.max(0, M.column + 44 - tableLeft(M, b)); // the table keeps clear of the words
  return between(a, b, soft(k), M.H);
}
// The left edge of the table (its far left corner and the way of its edges), and where it crosses the lower edge of the window.
export const TABLE = { turn: -4, corner: [-0.66, -1.2] };
export function onTable(M, x, z) { const a = TABLE.turn * RAD; return [x * Math.cos(a) + z * Math.sin(a), M.floor, -x * Math.sin(a) + z * Math.cos(a)]; }
export function tableLeft(M, v) { let a = -1.2, b = 3; for (let i = 0; i < 24; i++) { const m = (a + b) / 2; if (project(v, onTable(M, TABLE.corner[0], m), M.H)[1] < M.H) a = m; else b = m; } return project(v, onTable(M, TABLE.corner[0], a), M.H)[0]; }
export const cover = (k) => smooth(part(k, 0.17, 0.34));                                            // how much of telephone and table is there: the words must be free of them first
export const LAND = { first: 140, each: 120, travel: 380, time: 260 }; // ms after the telephone lies still: the numbers leave the small photo one after the other and run into their rows; last comes the time of the reading
// Whatever passes on the way, behind the words and behind the log in link stays the page: during a move the picture runs out softly at its upper edge (as it always does on a phone) and, with the
// table, along the column of words. Returns where both begin: { top, left } in pixels, null where nothing is needed. At rest nothing is covered.
export function edges(M, P) {
  const k = P - (P > 2 ? 2 : 1), on = P > 1 && P < 2 ? smooth(part(k, 0.14, 0.40)) * (1 - smooth(part(k, 0.965, 1))) : P > 2 ? 1 - smooth(part(k, 0.82, 1)) : 0; // (the edge of the table has passed the link at 0.81)
  return { top: on > 0 ? mix(-64, M.narrow ? 38 : 50, on) : null, soft: M.narrow ? 40 : 64, left: P > 2 && !M.narrow ? M.column + 5 : null };
}
