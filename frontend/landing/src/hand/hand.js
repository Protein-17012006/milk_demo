// The hand of the landing page. What the visitor touches, how it moves, where it comes to rest.
// No dependencies and no DOM in here (wire() at the end ties it to pointer, fingers and keys). The page only draws what stands in hand.units,
// hand.pushers, hand.box and hand.tickets after every step(). Places as on the page: x to the right, y up, z towards the visitor, one unit is 100 mm.
// Seconds and radians. No library.
//
//   const hand = new Hand({ layout, units, view, size: [w, h], words });    layout, units, view as in chung/goc-may.json; words: boxes [x, y, w, h] nothing is carried over
//   hand.point(x, y)  hand.press(x, y, touch)  hand.move(x, y)  hand.release()  hand.cancel()       pixels of the picture
//   hand.take(product)  hand.back(product)  hand.allBack()  hand.stepBox()  hand.cover(product | null)      for lists, buttons, keys
//   hand.step(dt) -> true while something moves;   hand.on = (what, data) => ...   "touch" "land" "row" "empty" "thud" "rest"
//   hand.ready: a second after the last touch, and all at rest: now the shelf may be read. While it is read set hand.reading = true: pointing then moves nothing, a touch still does.
//   hand.calm = true: less movement: nothing flies or swings, every action is done at once and hand.on("melt") comes just before, so that the page can fade over
//   many things on their way at once (allBack, turnTo): each one sets off as soon as its way is free, so nobody flies through anybody
//   hand.snapshot() -> a few numbers: how many stand in every lane, where the box is;   hand.turnTo(snapshot): the goods fly to how they stood then (What changed)
//   hand.settle(): brings everything to its end at once (the shelf leaves the window)      hand.resize(view, size, words)
const { sin, cos, abs, min, max, sqrt, exp, hypot, sign, PI } = Math, DEG = PI / 180, G = 98.1; // gravity, true to scale
// the three shapes: w, d half of width and depth, h height; heavy: how hard they are to push (the can is 1); back: how quickly a tilted one falls back on its foot; rod: a line with a thickness that
// stands for the whole thing where two of them meet in the air [along the height or the width, half its length, its thickness]; carry: how high its middle is carried in front of the shelf, at the basket, over it
export const SIZE = {
  can: { w: 0.378, d: 0.375, h: 2.3, heavy: 1, back: 19, rod: ["h", 0.765, 0.385], carry: [1.62, 0.86, 0.8], heap: 1.02 },
  tin: { w: 0.49, d: 0.274, h: 0.784, heavy: 2, back: 60, rod: ["w", 0.15, 0.34], carry: [0.88, 0.36, 0.28], heap: 0.76 },
  brick: { w: 0.254, d: 0.193, h: 1.24, heavy: 1.4, back: 21, rod: ["h", 0.4, 0.22], carry: [1.1, 0.36, 0.3], heap: 0.8 },
};
// where things may lie in the basket, from the shelf's side (-) to the visitor's (+): a can takes the whole depth, a carton the back or the front half, a tin one of three places.
// The first one is taken first: it is the one that is seen best (the lower edge of the window cuts the front of the basket)
export const TRACKS = { can: [0], brick: [-0.635, 0.635], tin: [0.01, -0.79, 0.81] };
export const FEEL = {
  // pointing: a front one leans to the visitor and turns its label after the pointer, one further back rises out of the row. [speed of the spring, damping]
  lean: 4 * DEG, turn: 8 * DEG, rise: 0.14, look: [26, 0.62],
  // in the hand
  carry: [23, 0.86], swing: [21, 0.5], perSpeed: 1.25 * DEG, most: 15 * DEG, lay: [17, 0.8], laid: 70 * DEG, slop: 5, slopTouch: 8, overFinger: 56,
  // flights: from the front row, from further back (lifting out + flying), home again
  take: 0.5, lift: 0.17, over: 0.43, home: 0.52, apart: 0.05, apartLane: 0.2, patience: 2.5,
  // a row on its spring: pull and drag of the pusher (alone it is quicker)
  pull: 60, drag: 14, alone: 78, nod: 0.75 * DEG,
  // the box: how much the neighbours tremble when it comes down
  tremble: 0.8 * DEG,
};
const clamp = (x, a = 0, b = 1) => min(b, max(a, x)), smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); }, mix = (a, b, k) => a + (b - a) * k;
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const qmul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
const qaxis = (x, y, z, a) => { const s = sin(a / 2); return [x * s, y * s, z * s, cos(a / 2)]; }, qrot = (q, v) => { const u = [q[0], q[1], q[2]], t = cross(u, v).map((k) => 2 * k); return add(add(v, t, q[3]), cross(u, t)); };
const near = (a, b) => b + ((((a - b + PI) % (2 * PI)) + 2 * PI) % (2 * PI)) - PI; // the same turn as a, the short way from b
const chance = (n) => { const s = sin(n * 127.1 + 11.7) * 43758.5453; return (s - Math.floor(s)) * 2 - 1; }; // -1..1, always the same for the same n

// How far two things are from each other (below 0: how deep they are in each other), and which way from a to b. A can is a cylinder, the others are boxes: if there is a gap, one of a few directions shows it.
const frame = (q) => [qrot(q, [1, 0, 0]), qrot(q, [0, 1, 0]), qrot(q, [0, 0, 1])], reach = (s, can, A, n) => { const y = dot(n, A[1]); return (s.h / 2) * abs(y) + (can ? s.d * sqrt(max(0, 1 - y * y)) : s.w * abs(dot(n, A[0])) + s.d * abs(dot(n, A[2]))); };
export function between(a, b) {
  const A = (a.axes ||= frame(a.q)), B = (b.axes ||= frame(b.q)), ca = a.kind === "can", cb = b.kind === "can", d = add(b.c, a.c, -1), one = ca ? [A[1]] : A, two = cb ? [B[1]] : B; let gap = -1e9, way = [0, 1, 0];
  const look = (n) => { const l = hypot(n[0], n[1], n[2]); if (l < 1e-3) return; n = [n[0] / l, n[1] / l, n[2] / l]; const s = dot(d, n), g = abs(s) - reach(a.size, ca, A, n) - reach(b.size, cb, B, n); if (g > gap) { gap = g; way = s < 0 ? [-n[0], -n[1], -n[2]] : n; } };
  for (const n of one) look(n); for (const n of two) look(n); if (ca) look(add(d, A[1], -dot(d, A[1]))); if (cb) look(add(d, B[1], -dot(d, B[1]))); if (gap < 0) { look(d); for (const m of one) for (const n of two) look(cross(m, n)); } return [gap, way];
}

// ---- a spring, solved exactly: the same movement at 30, 60 or 144 pictures a second
export function spring(s, to, [w, z], dt) {
  const d = s.x - to;
  if (z >= 1) { const e = exp(-w * dt), b = s.v + w * d; s.x = to + (d + b * dt) * e; s.v = (s.v - w * b * dt) * e; return s; }
  const k = w * sqrt(1 - z * z), e = exp(-z * w * dt), c = cos(k * dt), n = sin(k * dt), b = (s.v + z * w * d) / k;
  s.x = to + e * (d * c + b * n); s.v = e * (s.v * c - ((z * w * s.v + w * w * d) / k) * n); return s;
}
const S = (x = 0) => ({ x, v: 0 }), asleep = (s, to = 0, a = 4e-4, b = 4e-3) => { if (abs(s.x - to) > a || abs(s.v) > b) return false; s.x = to; s.v = 0; return true; };

// ---- from where one looks: the same sums as Stage.look on the page
export class Eye {
  constructor(v, [W, H]) {
    const y = v.yaw * DEG, p = v.pitch * DEG; this.f = H / 2 / Math.tan((v.fov * DEG) / 2); const far = this.f / v.s; this.cx = v.cx; this.cy = v.cy; this.s = v.s; this.W = W; this.H = H;
    this.back = [sin(y) * cos(p), sin(p), cos(y) * cos(p)]; this.right = [cos(y), 0, -sin(y)]; this.up = cross(this.back, this.right); this.at = add(v.t, this.back, far);
  }
  ray(x, y) { return { o: this.at, d: add(add(this.back.map((k) => -k), this.right, (x - this.cx) / this.f), this.up, -(y - this.cy) / this.f) }; }
  project(p) { const r = add(p, this.at, -1), k = this.f / -dot(r, this.back); return [this.cx + dot(r, this.right) * k, this.cy - dot(r, this.up) * k]; }
}

// ---- the basket: things lie side by side with their tops to the shelf, so one plane across them is enough. Cans are circles, cartons and tins are boxes; two things
// only touch if they share a part of the basket's depth (TRACKS). Positions first, speeds after (small steps, no springs), so nothing sinks in and nothing explodes. `up`: how far a thing's far end
// is still in the air: it touches down with its near end first, then the other end slaps down.
const ROLL = 0.1; // rolling on wire and paper is not free: as long as the push is smaller than this share of the load, a can does not roll at all
export class Pile {
  constructor(b) { this.b = b; this.all = []; this.awake = false; this.calmFor = this.since = 0; this.hit = null; }
  add(o) {
    const can = o.kind === "can", s = SIZE[o.kind], m = s.heavy, i = can ? 0.6 * m * s.w * s.w : (m * (s.w * s.w + s.d * s.d)) / 3;
    const b = { track: 0, a: 0, vx: 0, vy: 0, w: 0, up: 0, vup: 0, ...o, can, r: s.w, hw: s.w, hh: s.d, long: s.h, im: 1 / m, ii: 1 / i, load: 0, fresh: true }; this.all.push(b); this.wake(); return b;
  }
  remove(b) { const i = this.all.indexOf(b); if (i >= 0) this.all.splice(i, 1); this.wake(); }
  wake() { this.awake = true; this.calmFor = this.since = 0; }
  // Where the walls are at this height (inner faces).
  side(y, s) { const { x0, x1, rim, flare } = this.b, k = clamp((y - this.b.y) / rim) * flare; return s < 0 ? x0 - k : x1 + k; }
  step(dt) {
    if (!this.awake) return false; const n = max(1, Math.ceil(dt * (this.coarse ? 200 : 480))), h = dt / n; for (let i = 0; i < n; i++) this.sub(h);
    this.calmFor += dt; this.since += dt; const least = 0.005 * (1 + 3 * max(0, this.since - 1)); // the longer it has been going on, the sooner a last slow creeping ends
    for (const b of this.all) if (!b.seen || b.up > 0 || hypot(b.x - b.seen[0], b.y - b.seen[1]) > least || abs(b.a - b.seen[2]) > least * 8) { this.calmFor = 0; for (const o of this.all) o.seen = [o.x, o.y, o.a]; break; }
    if (this.calmFor > 0.09) { this.awake = false; for (const b of this.all) b.vx = b.vy = b.w = 0; } return true;
  }
  sub(h) {
    const all = this.all; for (const b of all) { b.px = b.x; b.py = b.y; b.pa = b.a; if (b.im) b.vy -= G * h; b.ux = b.vx; b.uy = b.vy; b.uw = b.w; b.x += b.vx * h; b.y += b.vy * h; b.a += b.w * h; b.load = 0; }
    const list = this.touching(); for (let k = 0; k < 3; k++) { if (k === 2) for (const b of all) b.load = 0; for (const c of list) press(c, k === 2); if (k === 1) for (const c of list) for (const b of [c.A, c.B]) b.load += c.l * b.im; if (k === 1) for (const b of all) if (b.im && b.load > 0) { const d = b.a - b.pa; b.a -= sign(d) * min(abs(d), ROLL * b.load * b.r * b.ii / b.im); } }
    for (const b of all) { if (!b.im) continue; b.vx = (b.x - b.px) / h; b.vy = (b.y - b.py) / h; b.w = (b.a - b.pa) / h; }
    for (const c of list) if (c.l > 0) rub(c, h);
    for (const b of all) {
      if (!b.im) continue; const lo = this.b.x0 - this.b.flare + b.r * 0.9, hi = this.b.x1 + this.b.flare - b.r * 0.9; if (b.x < lo) { b.x = lo; b.vx = max(0, b.vx); } if (b.x > hi) { b.x = hi; b.vx = min(0, b.vx); }
      if (b.load > 0) {
        if (hypot(b.vx, b.vy) < 0.3 && abs(b.w) < 0.8) { const e = exp(-30 * h); b.vx *= e; b.vy *= e; b.w *= e; }
        if (b.fresh) { b.fresh = false; this.hit?.(b, -b.uy); }
      }
      if (b.up > 0) { if (b.load > 0 || b.vup) b.vup -= ((1.5 * G) / b.long) * cos(b.up) * h; b.up += b.vup * h; if (b.up <= 0) { b.up = 0; b.vup = b.vup < -1.2 ? -0.26 * b.vup : 0; if (b.vup) b.up = 1e-5; } }
    }
  }
  touching() {
    const out = [], { y: floor, rim, flare, x0, x1 } = this.b, all = this.all, ground = { x: 0, y: 0, a: 0, im: 0, ii: 0, px: 0, py: 0, pa: 0, vx: 0, vy: 0, w: 0, ux: 0, uy: 0, uw: 0 };
    const put = (A, B, nx, ny, d, x, y, mu = 0.32) => out.push({ A, B, nx, ny, d, ax: x - A.x, ay: y - A.y, bx: x - B.x, by: y - B.y, mu, l: 0, x: [A.x, A.y, A.a, B.x, B.y, B.a] });
    const tilt = flare / rim, tl = hypot(1, tilt);
    for (let i = 0; i < all.length; i++) {
      const b = all[i];
      if (b.im) {
        if (b.can) {
          if (b.y - b.r < floor) put(ground, b, 0, 1, floor - b.y + b.r, b.x, floor);
          for (const s of [-1, 1]) { // the wall up to the rim; above it the rim's wire
            const bx = s < 0 ? x0 : x1, k = clamp(((b.x - bx) * s * tilt + (b.y - floor)) / (1 + tilt * tilt), 0, rim), qx = bx + s * k * tilt, qy = floor + k, dx = b.x - qx, dy = b.y - qy, d = hypot(dx, dy) || 1, reach = b.r + (k >= rim ? 0.034 : 0.015);
            if (dx * s > 0 && k < rim) put(ground, b, -s / tl, tilt / tl, reach + d, qx, qy); else if (d < reach) put(ground, b, dx / d, dy / d, reach - d, qx, qy);
          }
        } else {
          const c = cos(b.a), n = sin(b.a);
          for (const [u, v] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
            const x = b.x + u * b.hw * c - v * b.hh * n, y = b.y + u * b.hw * n + v * b.hh * c; if (y < floor) put(ground, b, 0, 1, floor - y, x, y);
            for (const s of [-1, 1]) { const bx = (s < 0 ? x0 : x1) - s * 0.03, over = ((x - bx) * s - (y - floor) * tilt) / tl; if (over > 0 && y < floor + rim) put(ground, b, -s / tl, tilt / tl, over, x, y); }
          }
          for (const s of [-1, 1]) roundBox({ x: (s < 0 ? x0 : x1) + s * flare, y: floor + rim, r: 0.034 }, b, (nx, ny, d, x, y) => put(ground, b, nx, ny, d, x, y));
        }
      }
      for (let j = i + 1; j < all.length; j++) {
        const o = all[j]; if ((!b.im && !o.im) || !meet(b.kind, b.track, o.kind, o.track)) continue; const dx = o.x - b.x, dy = o.y - b.y, far = (b.can ? b.r : hypot(b.hw, b.hh)) + (o.can ? o.r : hypot(o.hw, o.hh)); if (dx * dx + dy * dy > far * far) continue;
        if (b.can && o.can) { const d = hypot(dx, dy) || 1e-6; put(b, o, dx / d, dy / d, b.r + o.r - d, b.x + (dx / d) * b.r, b.y + (dy / d) * b.r, 0.26); }
        else if (b.can) roundBox(b, o, (nx, ny, d, x, y) => put(b, o, nx, ny, d, x, y)); else if (o.can) roundBox(o, b, (nx, ny, d, x, y) => put(o, b, nx, ny, d, x, y)); else boxBox(b, o, (nx, ny, d, x, y) => put(b, o, nx, ny, d, x, y, 0.36));
      }
    }
    return out;
  }
  // How high the middle of a thing would come to rest if it were let down here (without rolling on).
  rests(kind, x, track, more = [], from = -9, to = 9) { // from, to: only what lies in this part of the depth
    const s = SIZE[kind], can = kind === "can", r = can ? s.w : s.d; let y = this.b.y + r;
    for (const o of [...this.all, ...more]) {
      if (!meet(kind, track, o.kind, o.track)) continue; const t = SIZE[o.kind], oc = o.kind === "can"; if (o.track + t.h / 2 < from + 0.05 || o.track - t.h / 2 > to - 0.05) continue;
      const dx = abs(o.x - x), flat = (can ? 0 : s.w * 0.98) + (oc ? 0 : t.w * 0.98), round = (can ? r : 0) + (oc ? t.w : 0), over = max(0, dx - flat); if (over >= (round || 0.02)) continue; // flat on flat, or a round thing on an edge, or two round ones
      y = max(y, o.y + (can ? 0 : r) + (oc ? 0 : t.d) + sqrt(round * round - (round ? over * over : 0)));
    } return y;
  }
  // The best place for one more: low, near where it comes from, and with something under both its ends.
  place(kind, want, x0, x1, more = []) {
    const s = SIZE[kind]; let best = null; TRACKS[kind].forEach((track, k) => { for (let x = x0; x <= x1 + 1e-6; x += 0.05) {
      const y = this.rests(kind, x, track, more), a = this.rests(kind, x, track, more, track, track + s.h / 2), b = this.rests(kind, x, track, more, track - s.h / 2, track), cost = y + 0.16 * abs(x - want) + 0.02 * k + 0.45 * abs(a - b); if (!best || cost < best.cost) best = { x, y, track, cost, kind }; } }); return best;
  }
}
function meet(a, s, b, t) { return abs(s - t) < (SIZE[a].h + SIZE[b].h) / 2 - 0.06 || a === "can" || b === "can"; }
// pushes two things apart along the line between them; the last time round it also holds them where they do not slide
function press(c, last) {
  const { A, B, nx, ny } = c, X = c.x, ra = c.ax * ny - c.ay * nx, rb = c.bx * ny - c.by * nx, W = A.im + B.im + A.ii * ra * ra + B.ii * rb * rb;
  const d = c.d - ((B.x - X[3] - A.x + X[0]) * nx + (B.y - X[4] - A.y + X[1]) * ny + (B.a - X[5]) * rb - (A.a - X[2]) * ra); if (d > 0) { const l = min(d, 0.03) / W; c.l += l; move(A, B, nx, ny, ra, rb, l); }
  if (last && c.l > 0) { const tx = -ny, ty = nx, sa = c.ax * ty - c.ay * tx, sb = c.bx * ty - c.by * tx, w = A.im + B.im + A.ii * sa * sa + B.ii * sb * sb, slip = (B.x - B.px - A.x + A.px) * tx + (B.y - B.py - A.y + A.py) * ty + (B.a - B.pa) * sb - (A.a - A.pa) * sa, l = -slip / w; if (abs(l) < c.mu * c.l) move(A, B, tx, ty, sa, sb, l); A.load += c.l * A.im; B.load += c.l * B.im; }
}
function move(A, B, nx, ny, ra, rb, l) { A.x -= A.im * l * nx; A.y -= A.im * l * ny; A.a -= A.ii * ra * l; B.x += B.im * l * nx; B.y += B.im * l * ny; B.a += B.ii * rb * l; }
function rub(c, h) { // speeds after the push: a small bounce, and friction where it slides
  const { A, B, nx, ny } = c, tx = -ny, ty = nx, ra = c.ax * ny - c.ay * nx, rb = c.bx * ny - c.by * nx, sa = c.ax * ty - c.ay * tx, sb = c.bx * ty - c.by * tx;
  const vn = (B.vx - A.vx) * nx + (B.vy - A.vy) * ny + B.w * rb - A.w * ra, was = (B.ux - A.ux) * nx + (B.uy - A.uy) * ny + B.uw * rb - A.uw * ra, dn = (was < -1.4 ? -0.27 * was : 0) - vn;
  const Wn = A.im + B.im + A.ii * ra * ra + B.ii * rb * rb, kick = (l, x, y, a, b) => { A.vx -= A.im * l * x; A.vy -= A.im * l * y; A.w -= A.ii * a * l; B.vx += B.im * l * x; B.vy += B.im * l * y; B.w += B.ii * b * l; }; kick(dn / Wn, nx, ny, ra, rb);
  const vt = (B.vx - A.vx) * tx + (B.vy - A.vy) * ty + B.w * sb - A.w * sa, Wt = A.im + B.im + A.ii * sa * sa + B.ii * sb * sb; kick(-sign(vt) * min(abs(vt) / Wt, (c.mu * c.l) / h), tx, ty, sa, sb);
}
function roundBox(o, b, put) { // circle o against box b; the line goes from o to b
  const c = cos(b.a), n = sin(b.a), dx = o.x - b.x, dy = o.y - b.y, u = dx * c + dy * n, v = -dx * n + dy * c, qu = clamp(u, -b.hw, b.hw), qv = clamp(v, -b.hh, b.hh); let eu = u - qu, ev = v - qv, d = hypot(eu, ev), pu = qu, pv = qv, depth;
  if (d > 1e-6) { depth = o.r - d; eu /= d; ev /= d; } else { const a = b.hw - abs(u), e = b.hh - abs(v); if (a < e) { eu = sign(u) || 1; ev = 0; depth = o.r + a; pu = eu * b.hw; } else { ev = sign(v) || 1; eu = 0; depth = o.r + e; pv = ev * b.hh; } }
  if (depth > 0) put(-(eu * c - ev * n), -(eu * n + ev * c), depth, b.x + pu * c - pv * n, b.y + pu * n + pv * c);
}
function boxBox(A, B, put) { // two boxes: the side with the smallest overlap, then the corners of the other that reach through it
  let best = 1e9, from = null, nx = 0, ny = 0; const half = (b, x, y) => abs(x * cos(b.a) + y * sin(b.a)) * b.hw + abs(-x * sin(b.a) + y * cos(b.a)) * b.hh;
  for (const [b, o] of [[A, B], [B, A]]) for (const k of [0, 1]) { let x = k ? -sin(b.a) : cos(b.a), y = k ? cos(b.a) : sin(b.a); const g = (o.x - b.x) * x + (o.y - b.y) * y; if (g < 0) { x = -x; y = -y; } const over = half(A, x, y) + half(B, x, y) - abs(g); if (over <= 0) return; if (over < best - 1e-4) { best = over; from = b; nx = x; ny = y; } }
  const o = from === A ? B : A, reach = half(from, nx, ny), c = cos(o.a), n = sin(o.a), tx = -ny, ty = nx, wide = half(from, tx, ty), pts = [[1, 1], [1, -1], [-1, 1], [-1, -1]].map(([u, v]) => [o.x + u * o.hw * c - v * o.hh * n, o.y + u * o.hw * n + v * o.hh * c]).map((p) => [p, reach - ((p[0] - from.x) * nx + (p[1] - from.y) * ny)]).filter(([, d]) => d > 0).sort((a, b) => b[1] - a[1]).slice(0, 2);
  for (const [p, d] of pts) { const s = (p[0] - from.x) * tx + (p[1] - from.y) * ty, k = clamp(s, -wide, wide) - s, f = from === A ? 1 : -1; put(nx * f, ny * f, d, p[0] + tx * k, p[1] + ty * k); }
}

// where a thing is, t seconds after it has set off, and how it is turned: [laid back, turned aside, about its own axis]
function along(legs, t) {
  let k = 0; while (k < legs.length - 1 && t >= legs[k].T) t -= legs[k++].T; const g = legs[k], T = g.T, x = min(1, t / T), a = 1 - x, h0 = (1 + 2 * x) * a * a, h1 = x * a * a * T, h2 = x * x * (3 - 2 * x), h3 = -x * x * a * T, b = 16 * x * x * a * a, c = [0, 1, 2].map((i) => h0 * g.p0[i] + h1 * g.v0[i] + h2 * g.to[i] + h3 * g.v[i] + b * g.hump[i]);
  if (g.aside) { const [m, n] = g.aside, y = clamp((x - m) / (n - m)), z = 1 - y, W = T * (n - m); c[0] = (1 + 2 * y) * z * z * g.p0[0] + y * z * z * W * g.v0[0] + y * y * (3 - 2 * y) * g.to[0] - y * y * z * W * g.v[0]; }
  const s = smooth((x - g.turn[0]) / (g.turn[1] - g.turn[0])); return { c, a: g.a0.map((v, i) => mix(v, g.a[i], s)) };
}
const turned = ([pitch, yaw, own]) => qmul(qmul(qaxis(0, 1, 0, yaw), qaxis(1, 0, 0, -pitch)), qaxis(0, 1, 0, own));

// ---- the hand
export class Hand {
  constructor({ layout, units, view, size, words = [] }) {
    const L = (this.layout = layout); this.eye = new Eye(view, size); this.words = words; this.calm = false; this.on = () => {}; this.time = 0; this.lastTouch = -9; this.frontEdge = L.board.z + L.board.d / 2; this.backEdge = L.board.z - L.board.d / 2;
    this.lanes = L.zones.flatMap((z, product) => Array.from({ length: z.lanes }, (_, lane) => ({ product, lane, kind: z.kind, half: z.half, x: z.x + (lane - (z.lanes - 1) / 2) * z.pitch[0], step: z.pitch[1], units: [], v: 0, pusher: 0, pv: 0 })));
    this.units = units.map((u, id) => { const lane = this.lanes.find((l) => l.product === u.product && l.lane === u.lane), o = { id, product: u.product, kind: u.kind, size: SIZE[u.kind], lane, where: "shelf", jx: u.p[0] - u.at[0], jz: u.p[2] - u.at[2], own: 2 * Math.atan2(u.q[1], u.q[3]), look: S(), turnTo: S(), rock: { a: 0, w: 0, x: 0, z: 1 }, c: [0, 0, 0], q: [0, 0, 0, 1], hidden: false }; o.turn = o.own; lane.units.push(o); return o; });
    for (const l of this.lanes) { l.units.sort((a, b) => units[a.id].row - units[b.id].row); l.units.forEach((u, k) => { u.z = this.homeZ(l, k); }); l.pusher = this.restOf(l); }
    this.pushers = this.lanes; this.tickets = L.zones.map(() => S()); this.taken = []; this.held = null; this.down = null; this.pointed = null; this.flying = new Set(); this.queue = []; this.asked = -1;
    const w = L.tray.w / 2, narrow = L.narrow; this.pile = new Pile({ x0: L.trayAt[0] - w + 0.02, x1: L.trayAt[0] + w - 0.02, y: L.floor + 0.055, rim: narrow ? 0.62 : 0.88, flare: 0.11 }); this.pile.hit = (b, v) => this.on("land", { unit: b.unit, speed: v });
    this.box = { x: L.boxHome[0], y: 0, vx: 0, vy: 0, goal: null, covers: null, held: false, sway: S(), squash: S(), rest: true, c: [...L.boxHome], q: [0, 0, 0, 1], high: 1 }; this.pose();
  }
  homeZ(l, k) { return this.layout.deep - l.half - k * l.step; }
  restOf(l) { const n = l.units.length; return n ? max(l.units[n - 1].z - l.units[n - 1].size.d - 0.02, this.backEdge + 0.2) : this.frontEdge - 0.2; }
  count() { return this.layout.zones.map((_, p) => (this.box.covers === p ? null : this.units.filter((u) => u.product === p && u.where === "shelf").length)); }
  next(product) { const waits = (u) => this.queue.some((q) => q.u === u); return this.lanes.filter((l) => l.product === product && l.units.length && !waits(l.units[0])).sort((a, b) => b.units.length - a.units.length)[0]?.units[0]; }
  get ready() { return this.quiet && !this.busy && this.time - this.lastTouch >= 1; }
  settle() { this.pile.coarse = true; for (let i = 0; i < 240 && (this.step(1 / 45) || !this.quiet); i++) if (this.held || this.box.held) break; this.pile.coarse = false; }
  resize(view, size, words) { this.eye = new Eye(view, size); if (words) this.words = words; }
  get quiet() { return !this.held && !this.flying.size && this.box.rest && !this.pile.awake && this.lanes.every((l) => !l.v && !l.pv); }
  touched(what, unit) { if (this.quietly) return; this.lastTouch = this.time; this.reading = false; this.on("touch", { what, unit }); if (this.calm && what !== "grab" && !this.held && !this.box.held && !this.settling) { this.settling = true; this.on("melt"); this.settle(); this.settling = false; this.lastTouch = this.time; } }

  // ---- pointing
  hits(u, o, d, c = u.c, q = u.q) { // a ray against the can (or carton) where it is now: how far, or Infinity
    const inv = [-q[0], -q[1], -q[2], q[3]], p = qrot(inv, add(o, c, -1)), r = qrot(inv, d), { w, h } = u.size; let a = -Infinity, b = Infinity;
    const slab = (s, v, e) => { const x = (-e - s) / v, y = (e - s) / v; a = max(a, min(x, y)); b = min(b, max(x, y)); }; slab(p[1], r[1], h / 2);
    if (u.kind === "can") { const A = r[0] * r[0] + r[2] * r[2], B = p[0] * r[0] + p[2] * r[2], C = p[0] * p[0] + p[2] * p[2] - w * w, D = B * B - A * C; if (D < 0) return Infinity; a = max(a, (-B - sqrt(D)) / A); b = min(b, (-B + sqrt(D)) / A); } else { slab(p[0], r[0], w); slab(p[2], r[2], u.size.d); }
    return a <= b && b > 0 ? a : Infinity;
  }
  hitsBox(o, d) { const { w, h, d: deep } = this.layout.box, [x, y, z] = this.box.c; let a = -Infinity, b = Infinity; for (const [s, v, lo, hi] of [[o[0], d[0], x - w / 2, x + w / 2], [o[1], d[1], y, y + h], [o[2], d[2], z - deep / 2, z + deep / 2]]) { const p = (lo - s) / v, q = (hi - s) / v; a = max(a, min(p, q)); b = min(b, max(p, q)); } return a <= b && b > 0 ? a : Infinity; }
  find(x, y) { // the one that leans towards the pointer also counts where it stood before, or it would flicker at its edge
    const { o, d } = this.eye.ray(x, y); let best = null, near_ = this.hitsBox(o, d); if (near_ < Infinity) best = "box";
    for (const u of this.units) { if (u.hidden || u.fly || u === this.held?.unit) continue; const t = min(this.hits(u, o, d), u === this.pointed ? this.hits(u, o, d, u.still.c, u.still.q) : Infinity); if (t < near_) { near_ = t; best = u; } } return best;
  }
  point(x, y) { this.at = x === null ? null : [x, y]; if (this.held || this.box.held) return; const f = x === null ? null : this.find(x, y); this.pointed = f && f !== "box" ? f : null; this.cursor = this.box.falls ? "none" : f ? "grab" : ""; if (this.pointed) { const [cx] = this.eye.project(this.pointed.c); this.side = clamp((x - cx) / (this.pointed.size.w * this.eye.s), -1, 1); } }
  show(product) { this.at = null; this.pointed = product === null ? null : this.next(product) || null; this.side = 0; }

  // ---- pressing, carrying, letting go
  press(x, y, touch = false) { const f = this.find(x, y); this.down = f ? { x, y, f, touch } : null; if (f) this.cursor = "grabbing"; if (touch) this.at = null; return !!f; }
  move(x, y) {
    const d = this.down; if (!d) return this.point(x, y); if (this.held || this.box.held) return this.carry(x, y); if (hypot(x - d.x, y - d.y) < (d.touch ? FEEL.slopTouch : FEEL.slop)) return;
    if (d.touch && abs(y - d.y) >= abs(x - d.x)) { this.down = null; return; } // a finger that goes up or down wants to scroll: that is the browser's
    if (d.f === "box") { this.grabBox(d.x, d.y); if (!this.box.held) { this.down = null; return; } this.cursor = "none"; } else if (!this.grab(d.f, d.x, d.y, d.touch)) { this.down = null; return; } this.carry(x, y);
  }
  release() { // a press that never moved is a click
    const d = this.down; this.down = null; this.cursor = this.box.held ? "none" : ""; if (this.held) return this.letGo(); if (this.box.held) return this.dropBox(); if (!d) return; if (d.f === "box") this.stepBox(); else this.act(d.f);
  }
  cancel() { this.down = null; this.cursor = ""; if (this.held) this.goHome(this.held.unit, this.held), (this.held = null); if (this.box.held) this.dropBox(); }
  act(u) { return u.where === "shelf" ? this.takeUnit(u) : u.where === "basket" ? this.backUnit(u) : false; }

  grab(u, x, y, touch) {
    if (u.where === "shelf" && (this.box.covers === u.product || this.boxed(u))) return false; let behind = null; if (u.where === "shelf") behind = this.leaveShelf(u) ? u.lane : null; else if (u.where === "basket") this.leaveBasket(u); else return false;
    const [cx, cy] = this.eye.project(u.c); u.where = "hand"; this.pointed = null; this.keep(u);
    this.held = { unit: u, dx: cx - x, dy: cy - y, touch, up: 0, p: u.c.map((k) => S(k)), sway: [S(), S(), S()], pitch: S(u.pitch || 0), yaw: S(u.yaw || 0), to: [...u.c], v: [0, 0, 0], behind }; this.touched("grab", u); return true;
  }
  // Where a hand holds things: upright in front of the shelf, further down a slope to the basket, over the basket level. One moves on the picture, the depth follows.
  surface(kind) { const k = [...SIZE[kind].carry], z = this.layout.trayAt[2], heap = this.pile.all.reduce((m, b) => max(m, b.y), -9) + SIZE[kind].heap; k[1] = max(k[1], heap); k[2] = max(k[2], heap - 0.04); return [[this.layout.deep + 0.47, k[0]], [z - 0.3, k[1]], [z + 0.7, k[2]]]; }
  onSurface(x, y, kind) {
    const { o, d } = this.eye.ray(x, y), P = this.surface(kind), at = (t) => add(o, d, t), t0 = (P[0][0] - o[2]) / d[2], p = at(t0); if (p[1] >= P[0][1]) return p;
    for (let i = 0; i < 2; i++) { const [z0, y0] = P[i], [z1, y1] = P[i + 1], nz = y0 - y1, ny = z1 - z0, t = ((z0 - o[2]) * nz + (y0 - o[1]) * ny) / (d[2] * nz + d[1] * ny), q = at(t); if (q[2] <= z1 || i === 1) return q[2] <= z1 ? q : at((P[2][1] - o[1]) / d[1]); }
  }
  carry(x, y) {
    if (this.box.held) { const b = this.box, r = this.eye.ray(x, y), p = add(r.o, r.d, (b.gz - r.o[2]) / r.d[2]), L = this.layout; b.hx = clamp(p[0] - b.gx, L.zones[0].x - 0.1, L.boxHome[0] + 0.15); b.hy = clamp(p[1] - b.gy, 0, 3.4); return; }
    this.held.x = x; this.held.y = y;
  }
  aim(h, dt) { // the place the hand asks for, kept off the words and inside the picture: at an edge the thing stays behind like on a short leash
    const u = h.unit, s = this.eye.s, lying = h.pitch.x / FEEL.laid; h.up = min(1, h.up + dt / 0.15); let x = (h.x ?? 0) + h.dx * (1 - 0.6 * lying), y = (h.y ?? 0) + h.dy * (1 - 0.6 * lying) - 7 * h.up - (h.touch ? FEEL.overFinger * h.up * (1 - 0.7 * lying) : 0);
    const w = u.size.w * s + 6 + lying * (u.size.h / 2) * abs(this.eye.right[2]) * s, sp = this.eye.back[1], cp = sqrt(1 - sp * sp), up = mix((u.size.h / 2) * cp + u.size.w * sp, (u.size.h / 2) * sp + u.size.d * cp, lying) * s + 5, leash = (v, lo, hi, give = 14) => (v < lo ? lo - give * (1 - exp((v - lo) / 90)) : v > hi ? hi + give * (1 - exp((hi - v) / 90)) : v); x = leash(x, w, this.eye.W - w); y = leash(y, up, this.eye.H - up * 0.7);
    const end = this.eye.project([-this.layout.board.w / 2, 0, this.frontEdge])[0]; // words are walls: the column beside the shelf stops a thing from the right, the headline from below, what stands at the bottom from above
    for (const now of ["beside", "above", "beside", "below"]) for (const [bx, by, bw, bh] of this.words) { // the column first: it may push a thing under the headline
      const kind = bx + bw < end + 10 ? "beside" : by + bh < this.eye.H * 0.4 ? "above" : "below"; if (kind !== now) continue; if (kind === "beside" ? y + up <= by : x <= bx - w || x >= bx + bw + w) continue; // the column reaches down to the edge of the window: under its last line one would only swing to and fro
      if (kind === "beside") x = leash(x, bx + bw + w + 12, 1e4, 8); else if (kind === "above") y = leash(y, by + bh * 0.95 + up, 1e4, 8); else y = leash(y, -1e4, by - up - 8, 8);
    }
    h.to = this.onSurface(x, y, u.kind); const L = this.layout, bx = L.trayAt[0], bw = L.tray.w / 2; const tip = h.touch ? this.onSurface(clamp(h.x ?? 0, 0, this.eye.W), min(h.y ?? 0, this.eye.H), u.kind) : h.to; h.over = max(h.to[2], tip[2]) > L.trayAt[2] - (h.over ? 1.5 : 1.35) && abs(h.to[0] - bx) < bw + (h.over ? 0.9 : 0.35); if (h.over && h.touch) h.to[2] = max(h.to[2], L.trayAt[2] - 1.1); // the thing hangs above the finger: the finger's own place counts as well
    if (h.over) { h.to[2] = min(h.to[2], L.trayAt[2] + 1.1); h.to[0] = clamp(h.to[0], bx - bw + u.size.w + 0.06, bx + bw - u.size.w - 0.06); const [qx, qy] = this.eye.project(h.to); for (const [wx, wy, ww, wh] of this.words) if (wx + ww < end + 10 && qy + up > wy && qy - up < wy + wh && qx < wx + ww + w + 4) h.to[0] += (wx + ww + w + 4 - qx) / (s * this.eye.right[0]); }
    // out of a back row: first up over those in front, then forward
    if (h.behind) { if (h.p[2].x > L.deep + 0.3 || !h.behind.units.length) h.behind = null; else { const top = u.size.h * 1.5 + 0.06; h.to[1] = max(h.to[1], top + 0.1); if (h.p[1].x < top - 0.12) h.to[2] = u.z; } }
  }
  stepHeld(dt) {
    const h = this.held; if (!h) return; const u = h.unit; if (h.x !== undefined) this.aim(h, dt); for (let k = 0; k < 3; k++) spring(h.p[k], h.to[k], FEEL.carry, dt);
    const lay = h.over ? smooth((h.p[2].x - (this.layout.trayAt[2] - 1.35)) / (h.touch ? 0.35 : 0.7)) : 0; spring(h.pitch, FEEL.laid * lay, FEEL.lay, dt); spring(h.yaw, 0, FEEL.lay, dt); u.pitch = h.pitch.x; u.yaw = h.yaw.x;
    const base = this.turnOf(u), axis = qrot(base, [0, 1, 0]), v = h.p.map((s) => s.v), fast = hypot(...v), m = this.calm ? 0 : min(FEEL.most, FEEL.perSpeed * fast) / (fast || 1), to = cross(axis, v).map((k) => k * m); // the foot stays behind, more the faster it goes; when it stops it swings through once
    for (let k = 0; k < 3; k++) spring(h.sway[k], to[k], FEEL.swing, dt); const s = h.sway.map((k) => k.x), a = hypot(...s), R = a > 1e-6 ? qaxis(s[0] / a, s[1] / a, s[2] / a, a) : [0, 0, 0, 1], grip = axis.map((k) => k * u.size.h * 0.2); this.dress(u, qmul(R, base), dt); u.c = add(add(h.p.map((k) => k.x), grip), qrot(R, grip), -1); h.v = v;
  }
  keep(u) { u.kept = { q: [...u.q], turn: null, k: 1 }; }
  dress(u, q, dt) {
    const s = u.kept; if (s) { if (!s.turn) { const e = qmul(s.q, [-q[0], -q[1], -q[2], q[3]]), g = e[3] < 0 ? -1 : 1, l = hypot(e[0], e[1], e[2]); s.turn = l < 1e-5 ? null : [(g * e[0]) / l, (g * e[1]) / l, (g * e[2]) / l, 2 * Math.atan2(l, abs(e[3]))]; if (!s.turn) { u.kept = null; u.q = q; return; } }
      s.k *= exp(-dt / 0.05); if (s.k < 0.004) u.kept = null; else q = qmul(qaxis(s.turn[0], s.turn[1], s.turn[2], s.turn[3] * s.k), q); } u.q = q;
  }
  turnOf(u) { return turned([u.pitch || 0, u.yaw || 0, u.own]); }
  letGo() {
    const h = this.held, u = h.unit; this.held = null; this.touched("drop", u); if (h.touch) this.at = null; if (h.over && h.p[2].x > this.layout.trayAt[2] - (h.touch ? 1.6 : 1.5)) { this.fallIn(u, h.v); return "basket"; }
    this.goHome(u, h); return "home";
  }
  goHome(u, h) { const v = h.v || [0, 0, 0]; if (this.box.covers === u.product && this.box.rest) return this.toBasket(u, this.freest(u, (k) => this.wayToBasket(u, v, false, k))); this.toShelf(u, this.freest(u, (k) => this.wayHome(u, v, k))); }

  // ---- by click, key or button: the same ways, flown by itself
  take(product) { if (this.box.covers === product) return this.cover(null); const u = this.next(product); return u ? this.takeUnit(u) : false; }
  back(product) { const u = [...this.taken].reverse().find((k) => k.product === product && k.where === "basket"); return u ? this.backUnit(u) : false; }
  takeUnit(u) { if (u.where !== "shelf" || (this.box.covers === u.product && this.box.rest)) return false;
    if (this.boxed(u) && this.box.goal === u.product) return this.cover(null); if (this.queue.some((q) => q.u === u)) return false;
    const over = u.lane.units[0] !== u, way = this.freest(u, (k) => this.wayToBasket(u, [0, 0, 0], over, k), 5); if (way.box && way.deep > 0.04) { this.queue.push({ u, go: "take", since: this.time, alone: true }); this.touched("take", u); return true; } // the box is over it or just passing: it sets off as soon as the box is out of its way
    this.leaveShelf(u); this.toBasket(u, way); this.touched("take", u); return true; }
  backUnit(u) { if (u.where !== "basket") return false; if (this.box.covers === u.product) this.cover(null); const way = this.freest(u, (k) => this.wayHome(u, [0, 0, 0], k)); this.leaveBasket(u); this.toShelf(u, way); this.touched("back", u); return true; }
  allBack() { // last taken, first back; the same lane gets its next one only when the one before stands
    const list = [...this.taken].reverse().filter((u) => u.where === "basket" || (u.fly && u.where === "basket-bound")); if (this.box.goal !== null) this.cover(null); if (!list.length) return false;
    for (const p of new Set(list.map((u) => u.product))) { const mine = list.filter((u) => u.product === p), lanes = mine.map((u) => u.lane).sort((a, b) => a.x - b.x); [...mine].sort((a, b) => a.c[0] - b.c[0]).forEach((u, k) => { u.lane = lanes[k]; }); } // the left one into the left lane: their ways do not cross
    this.queue = list.map((u) => ({ u, go: "back", since: this.time })).sort((a, b) => Math.round((b.u.c[1] - a.u.c[1]) / 0.35)); this.touched("all"); return true; // what lies on top goes first
  }
  // back to an earlier moment, or to now again: what is too much leaves its lane from the front, what is missing comes out of the basket, all in one flowing movement
  snapshot() { return { lanes: this.lanes.map((l) => l.units.length), box: this.box.goal }; }
  turnTo(s) {
    this.quietly = true; this.queue = []; if (this.box.goal !== s.box) this.cover(s.box); const wait = (u, go) => this.queue.push({ u, go, since: this.time }), free = this.units.filter((u) => u.where === "basket" || u.where === "basket-bound").sort((a, b) => a.c[0] - b.c[0]);
    this.lanes.forEach((l, i) => { for (let k = 0; k < l.units.length - s.lanes[i]; k++) wait(l.units[k], "take"); for (let k = l.units.length; k < s.lanes[i]; k++) { const j = free.findIndex((u) => u.product === l.product); if (j < 0) break; const [u] = free.splice(j, 1); u.lane = l; wait(u, "back"); } }); this.queue.sort((a, b) => (a.go !== b.go ? (a.go === "take" ? -1 : 1) : a.go === "back" ? Math.round((b.u.c[1] - a.u.c[1]) / 0.35) : 0));
    this.quietly = false; this.touched("turn");
  }
  // Who is waiting sets off when its way is free: the first one in the list that can. Nobody waits longer than FEEL.patience; then it goes the way that is freest.
  sendOff() {
    const now = this.time; if (now < (this.nextOff || 0)) return; if (this.flying.size) this.busyAir = now; const idle = now - (this.busyAir || 0), Q = (this.queue = this.queue.filter(({ u, go }) => (go === "take" ? (u.where === "shelf" && !(this.box.rest && this.box.covers === u.product)) || u.where === "home-bound" : u.where === "basket" || u.where === "basket-bound")));
    for (let n = 0, tries = 0; n < Q.length && tries < 4; n++) { // four looks a picture at most, one way for each at a time: it costs little even on a slow phone
      const i = (this.asked = (this.asked + 1) % Q.length), q = Q[i], { u, go, since } = q, l = u.lane; if (now - (l.off ?? -9) < FEEL.apartLane || (go === "take" && !q.alone && l.units[0] !== u)) continue; tries++; const v = u.fly?.now || [0, 0, 0], late = now - since > FEEL.patience, over = l.units[0] !== u, make = go === "take" ? (k) => this.wayToBasket(u, v, over, k) : (k) => this.wayHome(u, v, k), way = late ? this.freest(u, make) : make((q.k = ((q.k ?? -1) + 1) % 3)); if (!late && (way.deep = this.meets(u, way)) > 0.012 + max(0, min(idle, now - since) - 0.05) * 0.2) continue; // two that lean on each other: when nobody is in the air and still nobody can set off, they may brush a little
      Q.splice(i, 1); this.asked = -1; l.off = now; this.nextOff = now + FEEL.apart; this.quietly = true; if (go === "take") { if (u.where === "home-bound") { l.units.splice(l.units.indexOf(u), 1); this.taken.push(u); } else this.leaveShelf(u); this.toBasket(u, way); } else { if (u.where === "basket") this.leaveBasket(u); else this.taken.splice(this.taken.indexOf(u), 1); this.toShelf(u, way); } this.quietly = false; return;
    }
  }
  leaveShelf(u) { // says whether others stood in front of it
    const l = u.lane, k = l.units.indexOf(u); l.units.splice(k, 1); l.gone = { u, k }; if (this.pointed === u) this.pointed = null; u.pitch = u.yaw = 0; this.taken.push(u); if (!l.units.length) this.on("empty", { product: l.product, lane: l.lane }); return k > 0;
  }
  leaveBasket(u) { const b = u.body; u.pitch = PI / 2 - b.up; u.own = -b.a; this.pile.remove(b); u.body = null; this.taken.splice(this.taken.indexOf(u), 1); }

  // a flight: a curve with a start and an end speed and a hump, so it can begin in the middle of any other movement
  fly(u, way, end) { this.keep(u); u.off = null; u.fly = { ...way, t: 0, end }; this.flying.add(u); }
  route(u, legs, v0, more) { let p0 = [...u.c], a0 = u.body ? [PI / 2 - u.body.up, u.yaw || 0, -u.body.a] : [u.pitch || 0, u.yaw || 0, u.own], T = 0; for (const g of legs) { Object.assign(g, { p0, v0, a0 }); p0 = g.to; v0 = g.v; a0 = g.a; T += g.T; } return { legs, T, deep: 0, ...more }; }
  // Looks along a flight before it begins: how deep would it go into anybody else on their own ways, or where they stand and lie? Things of its own lane make room, whoever touches it now may go on touching it.
  meets(u, way) {
    const home = u.where !== "shelf", still = [], move = []; let worst = 0;
    for (const o of this.units) { if (o === u || o.hidden || o === this.held?.unit || (o.lane === u.lane && o.where !== "basket" && (home || o.where === "shelf"))) { if (o.fly && o !== u && o.lane === u.lane) move.push(o); continue; } if (o.fly) move.push(o); else still.push({ kind: o.kind, size: o.size, c: o.c, q: o.q, where: o.where }); }
    const mine = new Map(), where = (t) => { const k = Math.round(t * 1000); let s = mine.get(k); if (!s) { const p = along(way.legs, t); mine.set(k, (s = { kind: u.kind, size: u.size, c: p.c, q: turned(p.a) })); } return s; }, big = (s) => hypot(s.h / 2, s.w);
    for (const o of [...still, ...move]) { // one after the other: far apart means that nothing can happen for a while (nobody is quicker than 24 units a second against another)
      const far = big(u.size) + big(o.size); let t = 0, own = null; while (t <= way.T && worst < 0.3) {
        const me = where(t); let p = o; if (o.fly) { const k = o.fly.t + t; if (k > o.fly.T && o.lane === u.lane) break; const a = along(o.fly.legs, min(k, o.fly.T)); p = { kind: o.kind, size: o.size, c: a.c, q: turned(a.a) }; }
        const soft = way.aim && t > 0.8 * way.T && o.where !== "shelf" && o.where !== "home-bound" ? 0.06 : 0; // where it comes down it may knock against what lies there: they push each other aside, as in any basket
        let g = hypot(p.c[0] - me.c[0], p.c[1] - me.c[1], p.c[2] - me.c[2]) - far; if (g < 0.05) { [g] = between(me, p); own ??= min(0, g); g += soft; if (own - g > worst) { worst = own - g; this.why = o; } } t += max(0.006, g / 24);
      } }
    if (worst < 0.3) { // and the cardboard box, where it stands or on its way
      const L = this.layout, b = this.box, size = { w: L.box.w / 2, d: L.box.d / 2, h: L.box.h }, box = (t) => { const [x, y] = this.boxAt(t); return { kind: "box", size, c: [x, y + L.box.h / 2, 0], q: [0, 0, 0, 1] }; };
      for (let t = 0; t <= way.T; ) { const [g] = between(where(t), box(t)); if (!t && g < -0.05) { way.box = true; return 1; } if (-g > worst) { worst = -g; way.box = !b.rest; } t += max(0.006, g / 30); }
    } return worst;
  }
  // Would it have to fly through the box that is just being lifted or let down over it?
  boxed(u) { const b = this.box; return !b.rest && u.where === "shelf" && abs(u.lane.x - b.x) < this.layout.box.w / 2 + u.size.w && b.y < u.size.h + 0.8; }
  freest(u, make, many = 3) { let best = null; for (let k = 0; k < many; k++) { const way = make(k); way.deep = this.meets(u, way); if (!best || way.deep < best.deep - 0.004) best = way; if (best.deep <= 0.012) break; } return best; } // the usual way; a higher one (home: first straight up out of the heap); a higher and slower one; first straight up and then over everybody (taken quickly after another one)
  wayToBasket(u, v, over = false, k = 0) {
    const L = this.layout, P = this.pile, can = u.kind === "can", s = u.size, bx = L.trayAt[0], half = L.tray.w / 2 - s.w - 0.06, want = clamp(u.lane.x * 0.72 + bx * 0.28, bx - half, bx + half), best = P.place(u.kind, want, bx - half, bx + half, [...this.flying].filter((o) => o.fly?.aim).map((o) => o.fly.aim));
    const up = 13 * DEG, side = (chance(u.id + this.taken.length * 7) || 1) * 0.35, dir = sign(best.x - u.c[0]) || 1, back = best.track < 0, end = [dir * (0.7 + side), back ? -4 : -3.2, back ? 0 : 0.4], drop = 0.2; // into the back half: steeper, or it would go through the rear rim
    const goal = [best.x, best.y + (s.h / 2) * sin(up) + drop, this.depthOf(u, best.track)], angles = [PI / 2 - up, 0.02 * chance(u.id + 5), near(0.3 * chance(u.id * 5 + 2), u.own)], legs = [];
    if (over || k > 2) { const up = [1, 1, 1.3, 1, 1.35][k], top = max(u.c[1] + 0.3, s.h * 1.5 + 0.14) + (up - 1); over = true; legs.push({ to: [u.c[0], top, u.c[2] + 0.1], v: [0, 6, 11], T: FEEL.lift * up, a: [0, 0, u.own], hump: [0, 0, 0], turn: [0, 1] }, { to: goal, v: end, T: FEEL.over * [1, 1.1, 1.2, 1, 1.3][k], a: angles, hump: [0, 0.9 + 0.2 * (k % 3), 0.4], turn: [0.4, 0.97] }); }
    else legs.push({ to: goal, v: end, T: FEEL.take * (1 + 0.1 * k), a: angles, hump: [0, (can ? 0.32 : 0.42) + 0.3 * (best.y - P.b.y) + 0.6 * k + (back ? 0.4 : 0), 0.3 * k + (back ? 0.3 : 0)], turn: [0.16, 0.97], aside: v[0] ? null : [0.17, 1] });
    return this.route(u, legs, over ? [0, 9, 0] : add(v, [0, 6.2, 2.6]), { aim: best, last: end });
  }
  toBasket(u, way) { this.into(u, way.aim.track); u.where = "basket-bound"; this.fly(u, way, () => { u.where = "basket"; this.intoBasket(u, way.last, true); }); }
  depthOf(u, track) { return this.layout.trayAt[2] + track + 0.03 * chance(u.id * 3 + 1); }
  into(u, track) { u.track = track; u.zAt = this.depthOf(u, track); }
  intoBasket(u, v, flown) { const P = this.pile, up = max(0.001, PI / 2 - (u.pitch || 0));
    u.where = "basket"; u.zs = { x: u.c[2], v: flown ? 0.4 : 0 }; u.yawTo = 0.02 * chance(u.id + 5); u.body = P.add({ kind: u.kind, unit: u, x: u.c[0], y: u.c[1] - (u.size.h / 2) * sin(up), a: -u.own, vx: v[0], vy: v[1], w: 0, track: u.track, up, vup: up > 1.2 ? -1.6 : 0 }); }
  fallIn(u, v) { // let go over the basket: straight down if it hangs right over it, else the hand gives it the last bit of the way first
    const L = this.layout, w = L.tray.w / 2 - u.size.w - 0.08, vx = clamp(v[0], -6, 6), x = clamp(u.c[0] + vx * 0.1, L.trayAt[0] - w, L.trayAt[0] + w); let cost = 1e9, at = 0; // to the place that is low and right under it
    for (const t of TRACKS[u.kind]) { const c = this.pile.rests(u.kind, x, t) + 0.35 * abs(u.c[2] - L.trayAt[2] - t); if (c < cost) { cost = c; at = t; } } this.into(u, at); const dz = abs(u.c[2] - u.zAt), T = 0.07 + 0.11 * dz; if (dz < 0.3 && abs(u.c[0] - L.trayAt[0]) < w && u.pitch > 50 * DEG) return this.intoBasket(u, [vx, clamp(v[1], -4, 0), 0]);
    u.where = "basket-bound"; const end = [vx * 0.8, -2.6, 0]; this.fly(u, this.route(u, [{ to: [x, u.c[1] - 0.1, u.zAt], v: end, T: T + 0.05, a: [76 * DEG, 0, u.own], hump: [0, 0.06, 0], turn: [0, 1] }], v), () => { this.keep(u); this.intoBasket(u, end); });
  }
  wayHome(u, v, k = 0) { // home is the front of its own lane; the row makes room when the can pushes it
    const l = u.lane, own = u.body ? -u.body.a : u.own, goal = [l.x + u.jx, u.size.h / 2, this.homeZ(l, 0) + u.jz], low = u.c[1] < 0.6, a = [0, 0, near(u.turn, own)], end = [0, -1.7, -3.6];
    if (k === 1 && u.body) return this.route(u, [{ to: add(u.c, [0, 0.95, 0]), v: [0, 5, -3], T: 0.17, a: [PI / 2 - u.body.up, u.yaw || 0, own], hump: [0, 0, 0], turn: [0, 1] }, { to: goal, v: end, T: FEEL.home - 0.06, a, hump: [0, 0.35, 0.3], turn: [0, 0.75], aside: [0, 0.75] }], [0, 4, 0]); // something leans on it or beside it: first straight up, out of the heap
    return this.route(u, [{ to: goal, v: end, T: FEEL.home * (1 + 0.1 * k), a, hump: [0, (low ? 0.6 : 0.25) + 0.6 * k, (low ? 0.2 : 0.35) + 0.25 * k], turn: [0.1, 0.75], aside: [0, 0.75] }], add(v, [0, low ? 8 : 1.5, 0]));
  }
  toShelf(u, way) {
    const l = u.lane; u.where = "home-bound"; l.units.unshift(u); u.z = 9; this.fly(u, way, () => { u.where = "shelf"; u.z = this.homeZ(l, 0); u.pitch = u.yaw = 0; u.own = u.turn; this.kick(u, 0, 1, -0.55); this.on("land", { unit: u, speed: 3.6 }); });
  }
  stepFlight(u, dt) {
    const f = u.fly; f.t += dt; if (f.t >= f.T) { const g = f.legs.at(-1); u.c = u.where === "home-bound" || !u.off ? [...g.to] : add(g.to, u.off); u.off = null; [u.pitch, u.yaw, u.own] = g.a; u.fly = null; this.flying.delete(u); f.end(); return; }
    const s = along(f.legs, f.t); f.now = add(s.c, f.was || s.c, -1).map((k) => k / max(dt, 1e-4)); f.was = s.c; f.left = f.T - f.t; u.c = u.off ? add(s.c, u.off) : s.c; [u.pitch, u.yaw, u.own] = s.a; this.dress(u, this.turnOf(u), dt);
  }

  // When a visitor is quicker than the ways are free: where two would meet they push each other aside a little, a hair before they touch.
  apart(dt) {
    const F = [...this.flying]; if (!F.length) return; const as = (u) => ({ kind: u.kind, size: u.size, c: u.c, q: u.q });
    for (const u of F) { const was = (u.off ||= [0, 0, 0]), P = as(u); for (const o of this.units) {
      if (o === u || o.hidden || (o.fly && o.id < u.id) || (o.lane === u.lane && o.where !== "basket" && u.where === "home-bound") || (o.where === "shelf" && u.where !== "home-bound")) continue; if (abs(o.c[0] - u.c[0]) > 2.6 || abs(o.c[2] - u.c[2]) > 2.6) continue;
      const [gap, m] = between(as(o), P), free = u.fly.deep <= 0.012 && !(o.fly?.deep > 0.012), deep = (free ? -0.015 : o.fly ? 0.06 : 0) - gap; if (deep <= 0) continue; const k = min(1, dt * 40) * (o.fly ? 0.55 : 1); for (let i = 0; i < 3; i++) { was[i] += m[i] * deep * k; if (o.fly) (o.off ||= [0, 0, 0])[i] -= m[i] * deep * k; }
    } }
    for (const u of F) { const e = exp(-dt * (u.where === "home-bound" && u.fly.left < 0.16 ? 26 : 5)); u.off = u.off.map((x) => x * e); }
  }

  // ---- the rows on their springs: the pusher shoves the whole row forward until the first one stands at the lip; whatever is put in from the front shoves it back
  stepLane(l, dt) {
    const h = dt / 4; let busy = false;
    for (let i = 0; i < 4; i++) {
      let way = Infinity, free = false, arrived = 0, last = null; // way: how far forward the middle of the next one may stand
      const g = l.gone?.u; let hold = Infinity; if (g) { hold = g.c[2] - (g.size.h / 2) * sin(g.pitch || 0) - g.size.d * cos(g.pitch || 0) - g.size.d - 0.004 - g.jz; if (g.where === "shelf" || hold > this.homeZ(l, 0) + 0.02 || g.c[1] - (g.size.h / 2) * cos(g.pitch || 0) > g.size.h + 0.02) { l.gone = null; hold = Infinity; } }
      const inLane = (u) => u.c[1] - u.size.h / 2 < u.size.h && u.c[2] < 2.4 && abs(u.c[0] - l.x) < min(u.size.w * 2, 0.76), from = l.gone?.k ?? 0;
      for (const pass of [0, 1]) {
        let w = way; l.units.forEach((u, k) => { if (k === from) w = min(w, hold);
          if (u.where !== "shelf") { if (inLane(u)) w = min(w, u.c[2] - u.jz - l.step); return; } const home = this.homeZ(l, k);
          if (u.z > w) { u.z = w; busy = true; } else if (u.z < min(home, w) - 1e-5) { if (pass) { u.z = min(home, w, u.z + l.v * h); if (u.z > home - 1e-5) { u.z = home; arrived = l.v; } } else free = true; } w = u.z - l.step; if (pass) last = u;
        });
        if (!pass) { if (free) { l.v += (FEEL.pull / (1 + 0.1 * l.units.length) - FEEL.drag * l.v) * h; busy = true; } else l.v = 0; }
      }
      if (arrived > 0.4) { for (const u of l.units) if (u.where === "shelf") this.kick(u, 0.12 * chance(u.id), 1, sqrt(38 * FEEL.nod) * min(1, arrived / 3)); this.on("row", { product: l.product, lane: l.lane, speed: arrived }); }
      const coming = l.units.find((u) => u.where !== "shelf" && inLane(u)), stop = this.frontEdge - 0.2, end = last ? max(last.z - last.size.d - 0.02, this.backEdge + 0.2) : min(stop, coming ? coming.c[2] - coming.jz - coming.size.d - 0.02 : stop, hold + (g ? g.size.d : 0));
      if (l.pusher < end - 1e-5 || l.pv < 0) { l.pv += (FEEL.alone - FEEL.drag * l.pv) * h; l.pusher += l.pv * h; busy = true; if (l.pusher >= end) { l.pusher = end; l.pv = !last && end === stop && l.pv > 2 ? -0.24 * l.pv : 0; } } else { if (l.pusher > end + 1e-5) busy = true; l.pusher = end; l.pv = 0; }
    }
    return busy;
  }
  // a standing thing that was knocked rocks from edge to edge: each time quicker and smaller, not like a spring
  kick(u, x, z, w) { const r = u.rock, l = hypot(x, z) || 1; if (abs(w) < abs(r.w)) return; r.x = x / l; r.z = z / l; r.w = w; }
  stepRock(u, dt) { const r = u.rock; if (!r.a && !r.w) return false; const back = u.size.back, n = Math.ceil(dt * 21 * back), h = dt / n; for (let i = 0; i < n; i++) { const was = r.a; r.w -= sign(r.a || r.w) * back * h; r.a += r.w * h; if (was * r.a < 0 || (was !== 0 && r.a === 0)) { r.w *= 0.6; if (abs(r.w) < 0.12) { r.a = r.w = 0; return true; } } } return true; }

  // ---- the box: heavy, held with two hands. It follows the hand, but climbs over whatever stands in its way before it goes sideways. So it hangs higher than the pointer: a hand shown there would hold nothing but air,
  // and none is shown until it stands again (cursor "none", falls). While it is carried it already hangs over the place where it would come down, and gives way to the hand only by an eighth of the way: let go, it just falls
  over(a, b) { // how high its lower edge has to be on the way from a to b
    const L = this.layout, w = L.box.w / 2 + 0.012, lo = min(a, b) - w, hi = max(a, b) + w; let y = 0; for (const l of this.lanes) { const r = l.kind === "can" ? 0.391 : SIZE[l.kind].w; if (l.x + r > lo && l.x - r < hi) y = max(y, l.units.some((u) => u.where === "shelf") ? SIZE[l.kind].h + 0.14 : 0.72); }
    for (const z of L.zones) for (const x of [z.x0, z.x1]) if (x > lo && x < hi) y = max(y, 0.5); return y; // the clear dividers
  }
  grabBox(x, y) { const { o, d } = this.eye.ray(x, y), t = this.hitsBox(o, d), b = this.box; if (t === Infinity) return; const p = add(o, d, t); Object.assign(b, { held: true, falls: false, gx: p[0] - b.x, gy: p[1] - b.y, gz: p[2], hx: b.x, hy: b.y }); if (b.rest) b.sway.v += 0.35; b.rest = false; this.uncover(); this.touched("box"); }
  dropBox() { const b = this.box; b.held = false; b.falls = true; b.goal = this.under(b.hx); this.touched("box"); }
  under(x) { const L = this.layout; let best = null, d = abs(x - L.boxHome[0]); L.zones.forEach((z, k) => { const e = abs(x - z.x); if (e < d) { d = e; best = k; } }); return best; } // the place nearest to x: a product, or null, its own at the end of the shelf
  boxTo(b = this.box) { const L = this.layout, k = b.held ? this.under(b.hx) : b.goal, x = k === null ? L.boxHome[0] : L.zones[k].x; return b.held ? x + 0.12 * (b.hx - x) : x; } // where it is drawn to now
  uncover() { const p = this.box.covers; this.box.covers = null; if (p !== null) this.on("uncover", { product: p }); }
  cover(product) { const b = this.box; if (b.goal === product && !b.held && (b.covers === product || !b.rest)) return false; if (b.rest) b.sway.v += product === null ? -0.35 : 0.35; b.goal = product; b.held = b.rest = false; this.uncover(); this.touched("box"); return true; }
  stepBox() { const n = this.layout.zones.length, at = this.box.goal; return this.cover(at === null ? n - 1 : at === 0 ? null : at - 1); }
  stepTheBox(dt) {
    const b = this.box, L = this.layout, tx = this.boxTo(); spring(b.squash, 0, [72, 0.3], dt);
    if (!b.rest) { // it lets what is just flying out from under it pass before it comes down
      const n = Math.ceil(dt * 240), h = dt / n, under = [...this.flying].some((u) => u.c[2] - u.size.d < L.box.d / 2 && abs(u.c[0] - tx) < L.box.w / 2 + u.size.w);
      for (let i = 0; i < n && !b.rest; i++) if (this.moveBox(b, tx, h, under)) this.thud(-b.vy, tx);
    }
    spring(b.sway, -clamp(b.vx * 0.55 * DEG, -2.4 * DEG, 2.4 * DEG), [15, 0.55], dt); if (b.rest) b.sway.x = b.sway.v = 0; b.high = 1 + b.squash.x; b.c = [b.x, max(b.y, (L.box.w / 2) * abs(sin(b.sway.x))), 0]; b.q = qaxis(0, 0, 1, b.sway.x); return !b.rest || !asleep(b.squash, 0, 1e-4, 1e-3);
  }
  moveBox(b, tx, h, under) { // one small step towards tx; says when it stands
    const far = abs(tx - b.x), X = { x: b.x, v: b.vx }, Y = { x: b.y, v: b.vy }, need = this.over(b.x, tx), ahead = 0.05 + abs(b.vx) / 26, step = this.over(b.x, b.x + clamp(tx - b.x, -ahead, ahead)), at = far < 0.02, low = at ? 0 : need - 0.12, down = !b.held && !under && far < 0.5 && b.y > (at ? -1 : low); // 2.5 mm are free between it and the neighbours: it must hang exactly over its place before it goes down between them (need: 14 mm over their tops, so it may sink by 12 already)
    if (down) { Y.v = max(Y.v - G * h, -min(20, (low ? 0 : 3) + 22 * (b.y - low))); Y.x += Y.v * h; spring(X, tx, [38, 1], h); } // it falls as heavy things do, the last centimetres on the air that is caught under it
    else { spring(Y, b.held ? max(need, 0.12, b.hy) : need + 0.3, [b.held ? 24 : 16, 1], h); if (b.y > step - 0.06 && !(under && !b.held && far < 1.8)) spring(X, tx, [b.held ? 24 : b.falls ? 38 : 14, 1], h); else { X.v *= exp(-30 * h); X.x += X.v * h; } }
    b.x = X.x; b.vx = X.v; b.y = max(0, Y.x); b.vy = Y.v; return down && !low && b.y <= 0;
  }
  boxAt(t) { // where it will be t seconds from now, if nobody touches it
    const b = this.box; if (b.rest) return [b.x, 0]; const key = this.time + "/" + b.goal + "/" + b.held; if (this.boxKey !== key) { this.boxKey = key; const s = { ...b }, tx = this.boxTo(), way = (this.boxWay = [[s.x, s.y]]); let stands = false; for (let i = 0; i < 96; i++) { stands ||= this.moveBox(s, tx, 1 / 120, false); way.push(stands ? [tx, 0] : [s.x, s.y]); } } return this.boxWay[min(96, Math.round(t * 120))];
  }
  thud(v, x) {
    const b = this.box, L = this.layout; b.y = 0; b.vy = b.vx = 0; b.x = x; b.rest = true; b.falls = false; b.covers = b.goal; b.squash.v = -0.36 * min(1.4, v / 1.9); this.on("thud", { product: b.covers, speed: v });
    for (const u of this.units) if (u.where === "shelf" && u.product !== b.covers) { const d = max(0, abs(u.lane.x - x) - L.box.w / 2), a = FEEL.tremble * exp(-d / 1.3); if (a > 0.06 * DEG) u.shiver = { in: 0.012 * d, w: sqrt(2 * 19 * a) * (chance(u.id + 3) > 0 ? 1 : -1), x: 0.35 * chance(u.id + 9) }; }
  }

  // ---- every picture
  step(dt) {
    dt = min(dt, 0.05); this.time += dt; let busy = false; if (this.busy && this.at && !this.down) this.point(...this.at); const p = this.pointed; if (this.queue.length) { this.sendOff(); busy = true; }
    for (const u of this.units) {
      if (u.shiver && (u.shiver.in -= dt) <= 0) { this.kick(u, u.shiver.x, 1, u.shiver.w); u.shiver = null; } if (u.shiver) busy = true;
      const on = u === p && !u.fly && !this.calm && !this.reading && !(u.where === "shelf" && (this.box.held || !this.box.rest) && abs(u.lane.x - this.box.x) < 1.3) ? 1 : 0; spring(u.look, on, FEEL.look, dt); spring(u.turnTo, on ? this.side : 0, FEEL.look, dt); if (!asleep(u.look, on) | !asleep(u.turnTo, on ? this.side : 0)) busy = true; if (this.stepRock(u, dt)) busy = true;
    }
    this.tickets.forEach((t, k) => { const on = p?.product === k || this.held?.unit.product === k ? 1 : 0; spring(t, on, [on ? 30 : 14, 1], dt); if (!asleep(t, on)) busy = true; });
    for (const u of [...this.flying]) { this.stepFlight(u, dt); busy = true; } this.apart(dt); if (this.held) { this.stepHeld(dt); busy = true; }
    for (const l of this.lanes) if (this.stepLane(l, dt)) busy = true; if (this.pile.step(dt)) busy = true; if (this.stepTheBox(dt)) busy = true; this.pose(dt); if (this.busy && !busy) this.on("rest"); this.busy = busy; return busy;
  }
  pose(dt = 0) {
    const b = this.box; for (const u of this.units) {
      u.hidden = b.rest && b.covers === u.product && u.where === "shelf"; const { h, w, d } = u.size;
      if (u.where === "shelf") {
        const front = u.lane.units[0] === u, k = u.look.x, foot = [u.lane.x + u.jx, front ? 0 : FEEL.rise * k, u.z + u.jz], tx = u.rock.a * u.rock.x, tz = u.rock.a * u.rock.z + (front ? FEEL.lean * k : 0), a = hypot(tx, tz), q0 = qaxis(0, 1, 0, u.turn + FEEL.turn * u.turnTo.x); u.still = { c: [foot[0], h / 2, foot[2]], q: q0 };
        if (a > 1e-6) { const x = tx / a, z = tz / a, r = u.kind === "can" ? w : abs(x) * w + abs(z) * d, P = add(foot, [x * r, 0, z * r]), R = qaxis(z, 0, -x, a); u.c = add(P, qrot(R, add(add(foot, [0, h / 2, 0]), P, -1))); u.q = qmul(R, q0); } else { u.c = add(foot, [0, h / 2, 0]); u.q = q0; }
      } else if (u.where === "basket" && u.body) {
        const o = u.body; if (dt) { spring(u.zs, u.zAt, [18, 1], dt); u.yaw = mix(u.yaw || 0, u.yawTo, 1 - exp(-12 * dt)); } u.pitch = PI / 2 - o.up; u.own = -o.a; const lift = u === this.pointed || u.look.x > 0.001 ? 0.05 * u.look.x : 0; u.c = [o.x, o.y + (h / 2) * sin(o.up) + lift, u.zs.x]; u.still = { c: [o.x, o.y, u.zs.x], q: this.turnOf(u) }; this.dress(u, this.turnOf(u), dt);
      }
    }
  }
}

// ---- ties a hand to an element of the page. A finger: a tap takes, sideways carries, up and down scrolls the page; two fingers enlarge it, as everywhere. free(): may the shelf be touched now? wake(): start drawing again
export function wire(hand, el, { free = () => true, wake = () => {} } = {}) {
  const at = (e) => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }, offs = [], on = (o, name, f) => { o.addEventListener(name, f); offs.push(() => o.removeEventListener(name, f)); }; let id = null, last = null; // last: where the pointer was seen last
  el.style.touchAction = "pan-y pinch-zoom"; const after = () => { el.style.cursor = hand.cursor || ""; wake(); };
  on(el, "pointerdown", (e) => { if (!e.isPrimary) return drop(); /* a second finger: the page is being enlarged, whatever the first one held goes home */ if (!free() || e.button) return; if (hand.press(...at(e), e.pointerType === "touch")) { id = e.pointerId; el.setPointerCapture(id); } after(); });
  on(el, "pointermove", (e) => { if (id !== null ? e.pointerId !== id : e.pointerType === "touch" || !free()) return; last = e.pointerType === "touch" ? null : at(e); hand.move(...at(e)); after(); });
  on(el, "pointerup", (e) => { if (e.pointerId !== id) return; id = null; hand.release(); after(); if (hand.cursor === "none") setTimeout(() => { if (id === null && !hand.box.held && last) { hand.point(...last); after(); } }, 360); });
  const drop = () => { if (id === null) return; id = null; hand.cancel(); after(); }; on(el, "pointercancel", drop); on(el, "lostpointercapture", drop); on(window, "blur", drop); on(window, "keydown", (e) => { if (e.key === "Escape") drop(); });
  on(el, "pointerleave", () => { if (id === null) { hand.point(null); after(); } }); return () => offs.forEach((f) => f());
}
