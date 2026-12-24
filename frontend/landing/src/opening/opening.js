// The opening of the page. A pure function of time: the same moment always gives the same picture, so it can be skipped, repeated and filmed.
//   const o = new Opening(hand, { night, again });      hand: a Hand (hand/hand.js) with everything standing on the shelf
//   const f = o.at(ms)                                  ms since the 3D was ready -> { shutter, lamp, units: [{ c, q, alpha }], pushers: [z], line: { x, on }, led, rows: [0..1], said, busy }
//   o.rush(ms)                                          somebody touched, typed or scrolled: from this moment everything is at its end within 120 ms, and the touch works at once
// Draw f.units instead of hand.units as long as f.busy, then let the hand take over: the last picture here is the first one there, to the last digit.
// again: the visitor has been here before (sessionStorage): everything stands, only the light comes in.
import { WIDE, NARROW } from "./falls.js";
export const TIMES = { // milliseconds after the 3D is ready
  shutter: [0, 450], back: [50, 210], close: [950, 1140], led: [1000, 1160], line: [1080, 1930], write: 60, digit: 160, said: 1900, appear: 33, rush: 120,
  again: 700, tube: [[0, 0], [30, 0.34], [85, 0.30], [100, 0.03], [175, 0.03], [185, 0.55], [245, 0.50], [262, 0.06], [345, 0.06], [360, 0.60], [900, 1]], tubeAgain: [[0, 0], [500, 1]],
};
const { min, max, sin, cos, hypot } = Math, clamp = (x) => min(1, max(0, x)), smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); }, part = (t, [a, b]) => clamp((t - a) / (b - a));
const mul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
const turn = (q, y) => { const t = [2 * -q[2] * y, 0, 2 * q[0] * y]; return [q[3] * t[0] + q[1] * t[2] - q[2] * t[1], y + q[3] * t[1] + q[2] * t[0] - q[0] * t[2], q[3] * t[2] + q[0] * t[1] - q[1] * t[0]]; }; // (0, y, 0) turned by q

// The keys of one arrangement: per unit [[ms, x, y, z, a, b, c], ...]: how far its foot is from its place, and its turn against its rest.
export function open(text) {
  const b = Uint8Array.from(atob(text), (c) => c.charCodeAt(0)); let i = 0; const next = () => { let n = 0, s = 0, c; do { c = b[i++]; n |= (c & 127) << s; s += 7; } while (c & 128); return n & 1 ? -(n + 1) / 2 : n / 2; };
  return Array.from({ length: next() }, () => { const was = [0, 0, 0, 0, 0, 0, 0]; return Array.from({ length: next() }, () => was.map((v, k) => (was[k] = v + next())).map((v, k) => (k === 0 ? v : k < 4 ? v / 2000 : v / 5000))); });
}
const along = (keys, t) => { let n = 0; while (n < keys.length - 1 && t >= keys[n + 1][0]) n++; const a = keys[n], b = keys[min(n + 1, keys.length - 1)], u = b === a ? 0 : clamp((t - a[0]) / (b[0] - a[0])); return a.map((v, k) => v + (b[k] - v) * u); };

export class Opening {
  constructor(hand, { night = false, again = false } = {}) {
    const L = hand.layout, narrow = L.narrow, half = L.total / 2 + 0.1; Object.assign(this, { night, again, half, zones: L.zones, over: Infinity, keys: again ? null : open(narrow ? NARROW : WIDE) });
    this.home = hand.units.map((u) => ({ c: [...u.c], q: [...u.q], h: u.size.h, foot: [u.c[0], u.c[1] - u.size.h / 2, u.c[2]] })); this.lanes = hand.lanes.map((l) => ({ rest: l.pusher })); this.front = hand.frontEdge - 0.2; this.rear = hand.backEdge + 0.2;
    this.end = again ? (night ? TIMES.tubeAgain.at(-1)[0] : TIMES.again) : max(TIMES.line[1] + 140, ...this.keys.map((k) => k.at(-1)[0]));
  }
  rush(ms) { if (ms < this.over) this.over = ms; }
  at(ms) {
    const T = TIMES, r = this.over === Infinity ? 0 : smooth((ms - this.over) / T.rush), t = ms, end = (v) => v + (1 - v) * r, { night, again } = this; // r: how far a touch has brought everything to its end
    const shutter = night ? 1 : end(again ? smooth(t / T.again) : this.up(t)), lamp = night ? end(along(again ? T.tubeAgain : T.tube, t)[1]) : 1, x = -this.half + 2 * this.half * ((t - T.line[0]) / (T.line[1] - T.line[0])), reading = !again && !r;
    const units = this.home.map((h, i) => { if (again) return { c: h.c, q: h.q, alpha: 1 }; const k = this.keys[i], seen = clamp((t - k[0][0]) / T.appear), late = t < k[0][0]; if (late && !r) return { c: h.c, q: h.q, alpha: 0 }; const [, dx, dy, dz, a, b, c] = late ? k.at(-1) : along(k, t), w = 1 - r, l = hypot(a, b, c) * w; if (l < 1e-6 && !dx && !dy && !dz) return { c: h.c, q: h.q, alpha: max(seen, r) };
      const s = l < 1e-6 ? 0 : (sin(l / 2) * w) / l, q = mul([a * s, b * s, c * s, cos(l / 2)], h.q), m = turn(q, h.h / 2); return { c: [h.foot[0] + dx * w + m[0], h.foot[1] + dy * w + m[1], h.foot[2] + dz * w + m[2]], q, alpha: max(seen, r) }; });
    const pushers = this.lanes.map((l, i) => { if (again) return l.rest; const k = 5 * i, back = smooth(part(t, [T.back[0] + k, T.back[1] + k])), close = part(t, [T.close[0] + k, T.close[1] + k]) ** 2, z = this.front + (this.rear - this.front) * back; return (z + (l.rest - z) * close) * (1 - r) + l.rest * r; }); // pulled back out of the way, then the springs push them forward behind the goods until they knock
    const line = { x, on: reading ? smooth((t - T.line[0]) / 90) * (1 - smooth((t - T.line[1]) / 140)) : 0 }, rows = this.zones.map((z) => (again ? 1 : max(r, smooth((t - this.written(z)) / T.digit)))), led = reading ? sin(Math.PI * part(t, T.led)) : 0;
    return { shutter, lamp, units, pushers, line, led, rows, said: again || r === 1 || t >= T.said, busy: ms < min(this.end, this.over + T.rush) };
  }
  // The shutter: a pull that starts at once, and slows down when it is nearly up. At 0.04 the first light comes in under it.
  up(t) { const x = part(t, TIMES.shutter); return x <= 0 ? 0 : 0.035 + 0.965 * (1 - (1 - x) ** 1.7); }
  written(z) { const { line, write } = TIMES; return line[0] + ((z.x + z.reach + this.half) / (2 * this.half)) * (line[1] - line[0]) + write; } // when the number of a product appears: the line has just left its goods
}
