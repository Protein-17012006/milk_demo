// The logic of "How it works": a visitor's scroll and the clock go in, the state of the picture comes out. No library.
// Marks on the way set P (Rail) and the number of readings; everything else follows from them and from the clock.
import * as R from "./rail.js";
const { mix, smooth, part, clamp } = R;

// ---- the marks. at: how far one is, in steps (0..1 step one, 1..2 step two, 2..3 step three; below 0: in windows, the words are still on their way up)
export const MARKS = { room: -0.45, picture: 1, telephone: 2, readings: [0.1, 0.3, 0.5, 0.7, 0.88] };
export const goal = (at) => (at < MARKS.room ? 0 : at < MARKS.picture ? 1 : at < MARKS.telephone ? 2 : 3);
export const readingsAt = (at) => MARKS.readings.filter((m) => at >= m).length;

// Where one is on the way, from the page's own numbers. first: scrollY at which the words stand still, way: how far they stand (all three steps), vh: height of the window.
// The three steps are not equally long: the second has the most to do. Inside a step the way is even
export const SHARE = [0.6, 0.9, 0.6];
const WHOLE = SHARE.reduce((a, b) => a + b);
export const marksOf = (y, first, way, vh) => {
  if (y < first) return (y - first) / vh;
  let left = ((y - first) / way) * WHOLE;
  for (const [i, s] of SHARE.entries()) {
    if (left < s || i === SHARE.length - 1) return i + left / s;
    left -= s;
  }
};
// and back: scrollY of a mark
export const placeOf = (at, first, way, vh) => {
  if (at < 0) return first + at * vh;
  const i = Math.min(SHARE.length - 1, Math.floor(at));
  return first + ((SHARE.slice(0, i).reduce((a, b) => a + b, 0) + (at - i) * SHARE[i]) / WHOLE) * way;
};

// ---- the window's light: one place per reading. sun: hour of the day; wall: where the patch lies on the wall; sill: where it begins on the counter
// (It stops before the link "Log in" in the corner: behind the word it would have to be bleached)
export const lightOf = (n) => ({ sun: 0.5 + 0.032 * n, wall: { x: -11.9 + 1.4 * n, y: 7.4 - 0.10 * n, w: 7.0, h: 6.6 }, sill: -5.4 + 0.44 * n });
const between = (a, b, k) => ({
  sun: mix(a.sun, b.sun, k),
  wall: Object.fromEntries(Object.keys(a.wall).map((q) => [q, mix(a.wall[q], b.wall[q], k)])),
  sill: mix(a.sill, b.sill, k),
});
export const STEP = 280, BLINK = { after: 210, on: 120, off: 380 }; // ms: the light moves on; then the camera's light and the corners answer
const LONG_AGO = 1e5; // ms: whatever began then is over

export class Show {
  // counting: how long the marks need, landing: how long the numbers need on the telephone (the page sets the first from its plan)
  constructor(at) {
    Object.assign(this, { rail: new R.Rail(goal(at)), n: 0, light: { from: lightOf(0), to: lightOf(0), t0: -1e6 }, blink: -1e6, next: null, came: null, there: null, roomAt: null });
    Object.assign(this, { lit: [1, 0, 0], last: null, counting: 3000, landing: 1700, back: false });
  }
  // Everything at its end, nothing is played: somebody comes from somewhere else in the page, the window has another size, less movement is asked for
  settle(ms, at, to = goal(at)) {
    const n = at < 1 ? readingsAt(at) : MARKS.readings.length, was = ms - LONG_AGO;
    this.rail = new R.Rail(to);
    this.n = n;
    this.light = { from: lightOf(n), to: lightOf(n), t0: -1e6 };
    this.blink = -1e6;
    this.next = null;
    this.roomAt = to >= 1 ? was : null;
    this.came = to >= 2 ? was : null;
    this.there = to >= 3 ? was : null;
    this.back = to >= 3;
    this.last = ms;
  }
  step(ms, at) {
    const s = this, dt = s.last === null ? 0 : ms - s.last;
    s.last = ms;
    s.rail.go(goal(at), ms);
    const { p, done } = s.rail.at(ms), now = between(s.light.from, s.light.to, smooth((ms - s.light.t0) / STEP)), m = at < 1 ? readingsAt(at) : MARKS.readings.length;
    if (m !== s.n) { // backwards the light goes back, but nothing is read again
      s.light = { from: now, to: lightOf(m), t0: ms };
      if (m > s.n) s.next ??= Math.max(ms + BLINK.after, s.blink + BLINK.on + BLINK.off); // one that is on is never cut short, one that is waiting is never put off: it answers for both readings
      s.n = m;
    }
    if (s.next !== null && ms >= s.next) { s.blink = s.next; s.next = null; }
    const b = ms - s.blink, flash = b < 0 ? 0 : b < BLINK.on ? smooth(b / 45) : 1 - smooth((b - BLINK.on) / BLINK.off), k = clamp(Math.floor(at), 0, 2);
    s.lit = s.lit.map((v, j) => { const g = j === k ? 1 : 0, d = dt / 200; return Math.abs(g - v) <= d ? g : v + Math.sign(g - v) * d; });
    // when the room, the picture, the telephone were reached
    if (p > 0.985 && s.roomAt === null) s.roomAt = ms;
    if (p < 0.9) s.roomAt = null;
    if (p >= 1.995 && s.came === null) s.came = s.back ? ms - LONG_AGO : ms; // coming back from the telephone everything is counted already
    if (p > 2.0005 && s.came !== null) s.came = Math.min(s.came, ms - LONG_AGO); // whoever goes on before the counting is over takes all of it along: no number of a half finished count is ever shown
    if (p < 1.984) s.came = null;
    if (p >= 2.985 && s.there === null) s.there = ms;
    if (p < 2.5) s.there = null;
    s.back = p > 2.0005 || (s.back && p > 1.995);
    const c = s.roomAt === null ? 0 : clamp((ms - s.roomAt) / 160), slack = 1 - (1 - c) ** 3;
    const corners = p <= 1 ? mix(0.55, 1, flash) * smooth(c * 1.6) : s.came === null ? mix(0.55, 1, part(p, 1, 1.12)) : 1 - smooth((ms - s.came) / 200);
    const busy = !done || ms - s.light.t0 < STEP || b < BLINK.on + BLINK.off || s.next !== null || (s.came !== null && ms - s.came < s.counting) || (s.there !== null && ms - s.there < s.landing)
      || (s.roomAt !== null && c < 1) || s.lit.some((v) => v > 0 && v < 1); // (roomAt null: not in the room. Without asking, this never ended once one had scrolled up again)
    return {
      P: +p.toFixed(5), at: +at.toFixed(4), n: s.n, done, sun: p < 1 ? mix(0.36, now.sun, smooth(part(p, 0, 0.9))) : now.sun, hour: now.sun, wall: now.wall, sill: now.sill,
      led: p < 1.02 ? 0.1 + 0.9 * flash : 0.1, flash, corners, arms: p < 1.001 ? mix(0.4, 1, slack) : 1, out: p < 1.001 ? 1 - slack : 0,
      marks: s.came === null ? null : ms - s.came, land: s.there === null ? null : ms - s.there, lit: s.lit.map((v) => +v.toFixed(2)), busy,
    };
  }
}

