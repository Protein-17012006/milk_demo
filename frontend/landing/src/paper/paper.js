// Paper for "What changed": how a sheet looks, how it comes out, how it goes to the wall. Pure sums; the page puts them into elements (changes.js).
const rnd = (s) => () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646, clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
export const SHEET = { ratio: 1.6, edge: 12, tip: 11, feed: 420, cut: 90, drop: 9, print: [290, 800], mark: 800, words: 760, done: 960, fly: 480 };      // edge: white margin in px; tip: what looks out of the empty slot; milliseconds
// The wall. At rest `show` photos hang there; the older ones wait as a pile behind the last of them, and the page writes beside it how many ("3 more"). Pressed, the pile spreads and all of them hang there, a little smaller.
export const WALL = { show: 4, most: 7, first: 190, open: 172, shrink: 0.885, gap: 13, top: 88, pile: [7, 5], free: 254 };      // photos at rest, photos kept, width of the first one at rest and spread out (px), upper edge, how far a sheet of the pile looks out (px), room for the words beside it

// The outline of a sheet as a CSS path. Upper and lower edge: the teeth of the cutter; left and right: a mill edge with a few fibres. bow: the lower edge comes forward (px).
export function sheetPath(w, h, seed = 1, bow = 0) {
  const r = rnd(seed * 7919 + 17), f = (n) => n.toFixed(2), low = (x) => h - bow * 0.9 * (1 - 4 * (x / w - 0.5) ** 2) * -1 - bow; let d = `M0 ${f(1.2)}`;
  for (let x = 0; x < w - 1.6; x += 3.2) d += `L${f(x + 1.6)} ${f(0.2 + r() * 0.5)}L${f(Math.min(w, x + 3.2))} ${f(1.7 + r() * 0.5)}`;
  for (let y = 4; y < h - 4; y += 3 + r() * 5) d += `L${f(w - (r() < 0.10 ? r() * 0.7 : r() * 0.24))} ${f(y)}`;
  for (let x = w; x > 1.6; x -= 3.2) d += `L${f(x)} ${f(low(x) - 1.7 - r() * 0.5)}L${f(Math.max(0, x - 1.6))} ${f(low(x) - 0.2 - r() * 0.5)}`;
  for (let y = h - 4; y > 4; y -= 3 + r() * 5) d += `L${f(r() < 0.10 ? r() * 0.7 : r() * 0.24)} ${f(y)}`; return d + "Z";
}
// The grain of the paper: made once on a small canvas, no file. Short pale and dark fibres over a fine cloud.
export function grain(size = 160, seed = 5) {
  const c = document.createElement("canvas"), g = c.getContext("2d"), r = rnd(seed); c.width = c.height = size; const p = g.createImageData(size, size); for (let i = 0; i < p.data.length; i += 4) { const v = 249 + (r() + r() - 1) * 7; p.data[i] = v; p.data[i + 1] = v; p.data[i + 2] = v - 1.5; p.data[i + 3] = 255; } g.putImageData(p, 0, 0); g.lineCap = "round";
  for (let k = 0; k < 90; k++) { const x = r() * size, y = r() * size, a = r() * 6.28, l = 3 + r() * 8; g.strokeStyle = r() < 0.6 ? `rgb(120 110 95 / ${0.05 + r() * 0.08})` : `rgb(255 255 255 / ${0.3 + r() * 0.4})`; g.lineWidth = 0.5 + r() * 0.5; for (const [dx, dy] of [[0, 0], [size, 0], [-size, 0], [0, size], [0, -size]]) { g.beginPath(); g.moveTo(x + dx, y + dy); g.quadraticCurveTo(x + dx + Math.cos(a) * l * 0.5 + r() * 2, y + dy + Math.sin(a) * l * 0.5, x + dx + Math.cos(a) * l, y + dy + Math.sin(a) * l); g.stroke(); } }
  return c;
}
// A sheet under the slot, t ms after the paper began to move: y (px, 0 = in its place), how much it bends, how far the picture is (0..1), the marks (ms since they snapped), the words (0..1)
export function printing(t, h) {
  const s = SHEET, k = clamp(t / s.feed), late = (t - s.feed - s.cut) / 1000, fall = late > 0 ? 1 - Math.exp(-late * 26) * Math.cos(late * 34) : 0;
  // (while it comes out it hangs `drop` higher than where it will lie: so it never steps back when it is cut)
  return { out: k, y: -(h - s.tip) * (1 - k) - s.drop * (1 - fall), curl: k < 1 ? 0.12 + 1.35 * Math.min(1, k * 5) - 0.3 * k : 1 + 0.17 * Math.exp(-late * 9), front: clamp((t - s.print[0]) / (s.print[1] - s.print[0])), marks: t - s.mark, words: clamp((t - s.words) / 160) };
}
// The places on the wall: n = 0 the newest of the old ones. left, right: the free stretch over the shelf (px); open: 0 at rest, 1 spread out.
export function wallPlace(n, left, right, open = 0) {
  const W = WALL, row = (first, count, more) => { const whole = (first * (1 - W.shrink ** count)) / (1 - W.shrink) + W.gap * (count - 1) + more, k = Math.min(1.25, (right - left) / whole); return (i) => { let x = left; for (let j = 0; j < i; j++) x += (first * W.shrink ** j + W.gap) * k; const w = first * W.shrink ** i * k; return { x: x + w / 2, y: W.top, w }; }; };
  const rest = row(W.first, W.show, W.free), last = W.show - 1, a = rest(Math.min(n, last)), behind = Math.max(0, n - last); a.x += W.pile[0] * behind; a.y += W.pile[1] * behind; if (!open) return a;
  const b = row(W.open, W.most, 0)(n); return { x: a.x + (b.x - a.x) * open, y: a.y + (b.y - a.y) * open, w: a.w + (b.w - a.w) * open };
}
// The way from the slot to the wall: to the side first, then up, so the sheet never crosses the heading. a, b: { x, y, s, r } at the start and on the rail; k 0..1
export function wayToWall(a, b, k) { const i = 1 - k, cx = a.x + (b.x - a.x) * 0.86, cy = a.y + 46; return { x: i * i * a.x + 2 * i * k * cx + k * k * b.x, y: i * i * a.y + 2 * i * k * cy + k * k * b.y, s: a.s + (b.s - a.s) * smooth(k * 1.04), r: a.r + (b.r - a.r) * k + 4.5 * Math.sin(Math.PI * k) }; }
export const uneven = (seed) => { const r = rnd(seed * 104729 + 3); r(); return { tilt: (r() * 2 - 1) * 1.7, drop: r() * 4 }; };
export const carry = (u) => smooth(clamp(u) ** 0.84);                                                                  // a flight: fast off, slow in
export const push = (s) => (s > 0 ? 1 - (1 + 15 * s) * Math.exp(-15 * s) : 0);                                        // a slide with friction, s in seconds
export const swing = (s, much) => (s > 0 ? much * Math.exp(-7.5 * s) * Math.sin(19 * s) : 0);                          // one small swing, then rest
