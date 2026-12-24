// The telephone's page: what the website shows on a telephone. ONE page for How it works (it lies on the kitchen table, the photo on top) and for the closing (it leans on the
// shelf, scrolled past the photo). Plain canvas 2D, no imports: it is the picture of the telephone's screen, for a texture or for a flat canvas in the page.
//
//   import { paint, pageOf, scrollEnd } from "./phone-page.js";
//   canvas.width = 780; canvas.height = 1716;                                   // any size in the shape 390 : 858
//   paint(canvas, { counts: [4, 0, 3, 5, 4, 6], night: 0, scroll: 1, photo, pics, changed });
//
// counts   what the last reading found, product by product; null: covered, "Not in view". No other digit stands on this page.
// when     the sentence about the time of the reading, word for word as it stands in the list of the page ("Read a minute ago"); left out: "Read just now"
// night    0 day .. 1 night, the page's own number. The ground is exactly the page colour, so that telephone and page can melt together.
// scroll   0: the photo on top (How it works) .. 1: scrolled past the photo, the list under the header (the closing). In between: on the way, like a thumb pushes it.
// photo    picture or canvas of the camera's photo (already bent by the lens), shape `aspect`. marks: { box: [x, y, w, h], lines: Path2D or path text, none: the same in red }, in the photo's own pixels
// pics     { red, yellow, spam, green, cocoa, milk }: the small pictures of goods/pics (168 x 336, all in one scale)
// changed  { text: "Slide Cheese ran out", photo, marks } or null: the newest entry of "What changed". It lies below the list; without it the page ends there
// shine    { picture, strength } or nothing: what the glass mirrors (soi-day.webp), added as light over everything
// show     how much of each part is there (0..1), for the flight in How it works: { ground, head, photo, when, bar, row: (i) => .., number: (i) => .., line } ; all 1 if left out
// Wait for the font before the first picture: await Promise.all([600, 500].map((w) => document.fonts.load(`${w} 24px "Mona Sans"`)));
export const W = 390, H = 858, IDS = ["red", "yellow", "spam", "green", "cocoa", "milk"], NAMES = ["Slide Hot & Spicy", "Slide Cheese", "SPAM Classic", "Vinamilk Sweetened", "Vinamilk Chocolate", "TH true MILK"];
export const WORDS = { in: "In stock", low: "Low", out: "Out of stock", hidden: "Not in view" }, stateOf = (n) => (n === null || n === undefined ? "hidden" : n === 0 ? "out" : n <= 2 ? "low" : "in");

// ---- where things stand. aspect: width / height of the photo
const HEAD = 66, SIDE = 20;
export function pageOf(aspect = 1.78, n = 6) {
  const w = W - 2 * SIDE, h = w / aspect, when = HEAD + h + 12, rows = HEAD + h + 50, row = Math.min(92, (H - rows - 42) / n), end = rows + n * row, more = end + 50;
  return { photo: { x: SIDE, y: HEAD, w, h }, when, rows, row, n, end, more, moreText: more + 36, morePhoto: more + 70 };
}
export const scrollEnd = (P) => P.when - HEAD - 8;      // how far the page is pushed when it is past the photo: "Read just now" then stands right under the header
export const numberAt = (P, i, wide = 28, scroll = 0) => [W - SIDE - 2 - wide / 2, P.rows + (i + 0.5) * P.row - scroll * scrollEnd(P)];      // the middle of the i-th number

// ---- colours: those of the page (tokens.css), by its number `night`
const hex = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)), clamp = (x) => Math.min(1, Math.max(0, x)), mix = (a, b, k) => `rgb(${hex(a).map((v, i) => (v + (hex(b)[i] - v) * k).toFixed(1)).join(" ")})`;
const TONES = { page: ["#e4e9e7", "#101b2f"], steel: ["#b7c3c0", "#33455f"], mark: ["#f0630f", "#ff7a2b"], logo: ["#ec6f0c", "#f5821f"] }, WRITING = { ink: ["#17222c", "#e9eff5"], soft: ["#46545d", "#a9b8ca"], low: ["#913c09", "#ffa56b"], out: ["#a01a24", "#ff9a94"] };
export const tones = (night = 0) => { const i = clamp((night - 0.42) * 6.25); return Object.fromEntries([...Object.entries(TONES).map(([k, [a, b]]) => [k, mix(a, b, night)]), ...Object.entries(WRITING).map(([k, [a, b]]) => [k, mix(a, b, i)])]); };
const LOGO = "M16 0c7.100 0 12.800 1.900 12.800 4.300S23.100 8.500 16 8.500 3.200 6.600 3.200 4.300 8.900 0 16 0ZM3.200 6.300v4.400c0 2.500 5.700 4.600 12.800 4.600s12.800-2.100 12.800-4.600V6.300c-1.700 2.100-6.800 3.500-12.800 3.500S4.900 8.400 3.200 6.300ZM3.200 13.200v4.600c0 2.500 5.700 4.600 12.800 4.600s12.800-2.100 12.800-4.600v-4.600c-1.700 2.200-6.800 3.700-12.800 3.700S4.900 15.400 3.200 13.200ZM3.200 20.400v6.500C3.200 29.600 8.900 32 16 32s12.800-2.400 12.800-5.100v-6.500c-1.700 2.200-6.800 3.700-12.800 3.700S4.900 22.600 3.200 20.400Z";
const EMPTY = { can: [0.42, 0.97], tin: [0.44, 0.38], brick: [0.30, 0.57] }, KIND = { spam: "tin", green: "brick", cocoa: "brick", milk: "brick" }; // the dashed outline of something that is covered: share of the picture's height

export function paint(canvas, s) {
  const g = canvas.getContext("2d"), k = canvas.width / W, P = s.page || pageOf(s.aspect || (s.photo ? s.photo.width / s.photo.height : 1.78), s.counts.length), C = tones(s.night || 0), a = s.show || {}, is = (v) => (v === undefined ? 1 : v), names = s.names || NAMES, ids = s.ids || IDS, up = (s.scroll || 0) * scrollEnd(P);
  const part = (alpha, f) => { if (alpha > 0.002) { g.save(); g.globalAlpha *= Math.min(1, alpha); f(); g.restore(); } };
  const text = (t, x, y, size, weight, colour, o = {}) => { g.font = `${weight} ${size}px "Mona Sans", sans-serif`; g.fontStretch = o.wide ? "semi-expanded" : "normal"; g.letterSpacing = `${((o.tight ?? -0.01) * size).toFixed(2)}px`; g.textAlign = o.align || "left"; g.fillStyle = colour; g.fillText(t, x, y); };
  const lines = (m, x, y, w) => { if (!m) return; const [bx, by, bw] = m.box, q = w / bw, path = (d) => (typeof d === "string" ? new Path2D(d) : d); g.save(); g.beginPath(); g.rect(x, y, w, (w * m.box[3]) / bw); g.clip(); g.translate(x - bx * q, y - by * q); g.scale(q, q); g.globalAlpha *= m.alpha ?? 1; const hair = (s.night || 0) > 0.5 ? "rgb(16 27 47 / .72)" : "rgb(255 255 255 / .78)", wide = m.wide ?? 3.9;
    for (const [d, c] of [[m.lines, C.mark], [m.none, C.out]]) if (d) { const p = path(d); g.lineCap = "square"; g.strokeStyle = hair; g.lineWidth = wide + 2.2; g.globalAlpha *= m.hair ?? 1; g.stroke(p); g.globalAlpha /= m.hair || 1; g.lineCap = "butt"; g.strokeStyle = c; g.lineWidth = wide; g.stroke(p); } g.restore(); };
  g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H); g.textBaseline = "alphabetic"; g.imageSmoothingQuality = "high";
  part(is(a.ground), () => { g.fillStyle = C.page; g.fillRect(0, 0, W, H); });
  g.save(); g.translate(0, -up);
  // the camera's photo, and the marks of the reading on it
  if (s.photo && P.photo.y + P.photo.h - up > HEAD) part(is(a.photo), () => { g.drawImage(s.photo, P.photo.x, P.photo.y, P.photo.w, P.photo.h); lines(s.marks, P.photo.x, P.photo.y, P.photo.w); });
  part(is(a.when), () => text(s.when || "Read just now", SIDE, P.when + 21.5, 20, 600, C.ink));
  // the list: the same six rows as beside the shelf
  for (let i = 0; i < P.n; i++) part(a.row ? a.row(i) : 1, () => {
    const y = P.rows + i * P.row, n = s.counts[i], st = stateOf(n), middle = y + P.row / 2, tall = Math.min(72, P.row - 11), there = a.number ? a.number(i) : 1, pic = s.pics && s.pics[ids[i]];
    if (i < P.n - 1) { g.fillStyle = C.steel; g.fillRect(SIDE, y + P.row - 2, W - 2 * SIDE, 2); }
    if (st === "hidden") { const [w, h] = EMPTY[KIND[ids[i]] || "can"].map((v) => v * tall), x = SIDE + 4 + tall / 4 - w / 2, b = y + P.row - 2; g.strokeStyle = C.soft; g.lineWidth = 2; g.setLineDash([5, 4]); g.beginPath(); g.moveTo(x, b); g.lineTo(x, b - h + 4); g.arcTo(x, b - h, x + 4, b - h, 4); g.lineTo(x + w - 4, b - h); g.arcTo(x + w, b - h, x + w, b - h + 4, 4); g.lineTo(x + w, b); g.stroke(); g.setLineDash([]); }
    else if (pic) part(st === "out" ? 0.45 + 0.55 * (1 - there) : 1, () => g.drawImage(pic, SIDE + 4, y + P.row - 2 - tall, tall / 2, tall));
    text(names[i], 70, middle - 5, 23, 600, C.ink);
    part(there, () => {
      const c = { in: C.soft, low: C.low, out: C.out, hidden: C.soft }[st], ly = middle + 6.5; if (st === "out") { g.fillStyle = C.out; g.fillRect(SIDE, y + P.row - 2.5, 44, 3); }
      g.strokeStyle = g.fillStyle = c; g.lineWidth = 2; if (st === "hidden") g.setLineDash([3, 2.5]); g.beginPath(); g.roundRect(72, ly + 1, 9, 18, 2); g.stroke(); g.setLineDash([]); const full = { in: 1, low: 0.32, out: 0, hidden: 0 }[st]; if (full) { g.beginPath(); g.roundRect(71, ly + 20 * (1 - full), 11, 20 * full, 2.5); g.fill(); }
      text(WORDS[st], 91, middle + 23.5, 19, 500, st === "in" ? C.ink : c); text(n === null || n === undefined ? "–" : String(n), W - SIDE - 2, middle + 15.5, 44, 600, st === "out" ? C.out : st === "hidden" ? C.soft : C.ink, { wide: true, tight: -0.02, align: "right" });
    });
  });
  // below the list the page goes on, as the site does: what changed last
  if (s.changed && P.more - up < H) part(is(a.more), () => { text("What changed", SIDE, P.more + 21, 23, 600, C.ink, { wide: true, tight: -0.02 }); text(s.changed.text, SIDE, P.moreText + 19, 19, 500, C.ink); if (s.changed.photo) { g.drawImage(s.changed.photo, SIDE, P.morePhoto, P.photo.w, P.photo.h); lines(s.changed.marks, SIDE, P.morePhoto, P.photo.w); } });
  g.restore();
  // the header stays where it is; what is pushed up goes under it
  if (up > 0) { g.fillStyle = C.page; g.fillRect(0, 0, W, HEAD); part(clamp(up / 24), () => { g.fillStyle = C.steel; g.fillRect(0, HEAD - 1, W, 1); }); }
  part(is(a.head), () => { g.save(); g.translate(SIDE, 21); g.scale(25 / 32, 25 / 32); g.fillStyle = C.logo; g.fill(new Path2D(LOGO)); g.restore(); text("Project A", 55, 40, 18.5, 600, C.ink); });
  part(0.55 * is(a.bar), () => { g.fillStyle = C.ink; g.beginPath(); g.roundRect(135, 845, 120, 4, 2); g.fill(); });
  if (s.shine) part(s.shine.strength ?? 1, () => { g.globalCompositeOperation = "screen"; g.drawImage(s.shine.picture, 0, 0, W, H); });
}
