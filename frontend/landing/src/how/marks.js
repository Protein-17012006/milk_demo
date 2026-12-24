// What lies over the picture in "How it works", as SVG under the words: the four corners of the camera's photo in the room, and the counting on the photo: a name, the outlines, a number that grows
// with every outline. The numbers then run onto the telephone. The rules of the marks are those of scan/signs.js; everything here is a function of the state it is given.
import * as R from "../film/rail.js";
import * as D from "../scan/signs.js";
import { PRODUCTS } from "../products.js";

const NS = "http://www.w3.org/2000/svg",
  { mix, smooth, soft, part } = R,
  px = (v) => v.toFixed(1),
  PLATE = 24, // height of a name's plate and of a number
  SIZES = [1, 0.94, 0.88, 0.82]; // of the names: 16 to 13 px
const el = (name, more = {}, into) => {
  const e = document.createElementNS(NS, name);
  for (const k in more) e.setAttribute(k, more[k]);
  into?.append(e);
  return e;
};
const show = (e, a) => {
  e.style.visibility = a > 0.004 ? "visible" : "hidden";
  e.style.opacity = a > 0.996 ? "" : a.toFixed(3);
};
// ms after the picture lies still: the name comes first; then every unit gets its outline, one after the other, and with each the number on the rail grows by one; then the next product.
// nextAlone: on a phone, where a name leaves when the next one comes, it stays long enough to be read
export const COUNT = { first: 140, unit: 90, pace: 55, next: 150, nextAlone: 420 };

export class Counting {
  // layer: the page's own <svg> for marks. This group hangs in it only while the place has the say (come, away)
  constructor(layer) {
    this.layer = layer;
    const svg = (this.svg = el("g"));
    const pair = (g) => [el("path", { class: "hair", "stroke-linecap": "square" }, g), el("path", { class: "line" }, g)];
    this.frame = el("g", { class: "mark seen" }, svg);
    this.corners = pair(this.frame);
    const lines = el("g", {}, svg);
    this.P = PRODUCTS.map(({ name }, product) => {
      const g = el("g", { class: "mark" }, lines);
      return { name, product, g, paths: pair(g) };
    });
    for (const p of this.P) {
      p.label = el("g", { class: "name-plate" }, svg);
      p.stem = el("path", {}, p.label);
      p.plate = el("rect", { height: PLATE, rx: 2 }, p.label);
      p.text = el("text", { x: 8, y: 17.4 }, p.label);
      p.text.textContent = p.name;
      p.tag = el("g", { class: "tag" }, svg);
      p.halo = el("rect", { class: "halo", x: -0.5, y: -0.5, height: PLATE + 1, rx: 2.5 }, p.tag);
      p.rect = el("rect", { height: PLATE, rx: 2 }, p.tag);
      p.digit = el("text", { y: 17.7, "text-anchor": "middle" }, p.tag);
    }
    this.clear();
  }
  come() {
    if (!this.svg.isConnected) this.layer.append(this.svg);
  }
  clear() {
    for (const e of [this.frame, ...this.P.flatMap((p) => [p.g, p.label, p.tag])]) show(e, 0);
    this.was = "";
  }

  // The picture under them melts into another one: what stands here now goes in that time (and comes, if there is something new). It lies in a copy, so the marks themselves are free at once
  away(ms, back = false) {
    const seen = [this.frame, ...this.P.flatMap((p) => [p.g, p.label, p.tag])].some((e) => e.style.visibility === "visible");
    if (seen) {
      const old = this.svg.cloneNode(true);
      this.svg.after(old);
      old.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, easing: "ease-in-out" }).onfinish = () => old.remove();
    }
    this.clear();
    if (back) this.svg.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms, easing: "ease-in-out" });
    else this.svg.remove();
  }

  // ---- the shelf as it was photographed: M the sums of the rail (measure), info what a reading knows (shop.info), counts the numbers of the last reading
  arrange(M, info, counts) {
    const { layout: L, cardboard, covered } = info,
      q = M.photo,
      see = (x, y, z) => {
        const s = R.project(M.shot, [x, y, z], q.h),
          [u, v] = R.unlens(s[0] / q.w, s[1] / q.h, q.w / q.h);
        return [q.x + u * q.w, q.y + v * q.h];
      };
    const was = this.svg.isConnected; // (how wide a name is can only be asked in the page)
    this.come();
    Object.assign(this, { M, counts, covered, alone: M.narrow && q.w < 600 }); // alone: one name at a time (a tablet held upright has room for all six)
    const block = D.boxOfBlock(cardboard, L.box.w, L.box.h, L.box.d, see),
      face = D.faceOfBlock(cardboard, L.box.w, L.box.h, L.box.d, see),
      rail = L.board.z + L.board.d / 2;
    this.block = block;
    this.face = face;
    this.solid = [covered === null ? face : D.besideDashes(block, face)]; // what stands behind the cardboard box is closed at its edge
    for (const p of this.P) {
      const z = L.zones[p.product],
        n = counts[p.product];
      p.hidden = n === null;
      p.units = info.units.filter((u) => u.product === p.product && !p.hidden).sort((a, b) => a.lane - b.lane || a.row - b.row);
      p.boxes = p.units.map((u) => ({ box: D.boxOf(u.kind, u.p, 2 * Math.asin(u.q[1]), see), row: u.row, lane: u.lane }));
      p.empty = p.hidden ? block : D.boxOfEmpty(z, rail, see);
      p.ticket = see(z.x + (M.narrow ? 0 : 0.3), -0.165, rail);
      p.ticket[0] += M.narrow ? 0 : 6;
      p.top = p.boxes.length ? p.boxes.reduce((a, b) => (b.box.y < a.box.y ? b : a)).box : p.empty;
      // how it is written
      const kind = p.hidden ? "unseen" : p.units.length ? "seen" : "none";
      p.g.setAttribute("class", "mark " + kind);
      p.tag.setAttribute("class", "tag " + kind);
      p.paths[0].setAttribute("stroke-linecap", p.hidden ? "butt" : "square");
      p.w = Math.max(PLATE, 14 + 10 * String(n ?? 0).length);
      p.halo.setAttribute("width", p.w + 1);
      p.rect.setAttribute("width", p.w);
      p.digit.setAttribute("x", p.w / 2);
      p.digit.textContent = p.hidden ? "–" : n;
      p.said = p.hidden ? null : n;
      p.lw ??= p.text.getComputedTextLength() + 16;
      p.plate.setAttribute("width", px(p.lw));
    }
    this.all = this.P.flatMap((p) => p.boxes);
    this.name(q);
    let t = COUNT.first;
    this.plan = this.P.map((p) => {
      const at = t;
      t += COUNT.unit + Math.max(0, p.units.length - 1) * COUNT.pace + (this.alone ? COUNT.nextAlone : COUNT.next);
      return at;
    });
    this.planEnd = t;
    this.was = "";
    if (!was) this.svg.remove();
  }
  // The outlines as they lie on the photo once it has been counted, in its own pixels: for the telephone
  get finished() {
    const seen = this.P.map((p) => (p.boxes.length ? D.outlines(p.boxes.map((b) => ({ ...b, reach: 1 })), { marked: this.all, solid: this.solid }) : "")).join("");
    return { seen, none: this.P.map((p) => (!p.units.length && !p.hidden ? this.around(p, 0) : "")).join("") };
  }
  // four open corners round an empty place
  around(p, out) {
    return D.outline(
      D.grow(p.empty, D.MARK.pad + out),
      this.all.filter((b) => D.byDepth(b.box, p.empty) > 0).map((b) => D.grow(b.box, D.MARK.pad)),
      0.5,
    );
  }

  // ---- the names. Each stands as near over its goods as it can, on lines a plate apart, and a thin line leads down to them. No plate covers goods, another plate or somebody's line. Six names do not fit
  // side by side, and the goods are of three heights: so a small search finds the places, once for every reading.
  // A smaller photo (1366 x 768, 1280 x 720, a tablet) gets smaller names; where even those lie on each other, and on every phone, they come one after the other, each while its product is counted:
  // then nobody is in anybody's way. (tried with 58 states of the shelf in fourteen windows)
  name(q) {
    const from = q.w >= 860 ? 0 : q.w >= 810 ? 1 : q.w >= 760 ? 2 : 3;
    if (!this.alone && SIZES.slice(from).some((size) => this.search(q, size))) return;
    this.alone = true;
    this.search(q, 1);
  }
  // returns whether everybody has found a place of his own
  search(q, size) {
    const { alone } = this,
      h = PLATE * size,
      step = h + 8,
      wide = (p) => p.lw * size,
      edge = alone ? 6 : 12;
    const hit = (a, b, m) => a.x < b.x + b.w + m && b.x < a.x + a.w + m && a.y < b.y + b.h + m && b.y < a.y + a.h + m;
    const things = [
      ...this.all.map((b) => ({ ...D.grow(b.box, D.MARK.pad), of: this.P.findIndex((p) => p.boxes.includes(b)) })),
      { ...this.block, box: true, of: this.P.findIndex((p) => p.hidden) },
      ...this.P.filter((p) => !p.units.length && !p.hidden).map((p) => ({ ...p.empty, of: p.product })),
    ];
    // places for one name: on the common lines, right over its goods, or at the top of the photo. Where the box leaves no room above: on the box itself, without a line
    const places = (p, i, base) => {
      const cx = p.top.x + p.top.w / 2,
        end = p.top.y - 5,
        list = [],
        top = q.y + edge,
        ys = [
          [end - h - 8, 14],
          [top, 14],
        ]; // a line of its own costs a little: two names 3 px apart look like a mistake
      for (let y = base; y >= top; y -= step) ys.push([y, 0]);
      const add = (y, line, own) => {
        for (let k = 0; k <= 10; k++) {
          const shift = (Math.ceil(k / 2) * (k % 2 ? 1 : -1) * (wide(p) - 18)) / 10,
            plate = { x: cx - wide(p) / 2 + shift, y, w: wide(p), h };
          if (plate.x < q.x + edge || plate.x + plate.w > q.x + q.w - edge) continue;
          let cost = line * 0.55 + Math.abs(shift) * 0.5 + own;
          const way = { x: cx - 0.75, y: y + h, w: line ? 1.5 : 0, h: line };
          for (const t of things) {
            if (hit(plate, t, line ? 4 : 0)) cost += t.box ? (t.of === i ? (line ? 60 : 0) : 400) : 3000;
            if (line && t.of !== i && hit(way, t, 1)) cost += 40;
          }
          if (cost < 3000) list.push({ plate, line: way, cost });
        }
      };
      for (const [y, own] of ys) if (y >= top && end - y - h >= 6) add(y, end - y - h, own);
      if (!list.some((o) => o.cost < 400)) add(p.top.y + 8, 0, 60);
      if (!list.length) list.push({ plate: { x: Math.min(q.x + q.w - edge - wide(p), Math.max(q.x + edge, cx - wide(p) / 2)), y: top, w: wide(p), h }, line: { x: cx, y: top + h, w: 0, h: 0 }, cost: 3000 });
      return list;
    };
    const clash = (a, b) => !alone && (hit(a.plate, b.plate, 6) || hit(a.plate, b.line, 7) || hit(a.line, b.plate, 7));
    // the cheapest set of places in which nobody is in anybody's way: one name after the other, cheapest place first, given up as soon as it cannot get cheaper than the best so far
    let best = { all: 3000, at: null },
      first = null;
    const find = (W) => {
      const order = W.map((_, i) => i).sort((a, b) => W[a].length - W[b].length);
      for (const w of W) w.sort((a, b) => a.cost - b.cost);
      const rest = [...order.map((_, d) => order.slice(d).reduce((s, i) => s + W[i][0].cost, 0)), 0],
        at = [];
      let tried = 0;
      first ??= W.map((w) => w[0]);
      const go = (d, sum) => {
        if (d === order.length) {
          best = { all: sum, at: [...at] };
          return;
        }
        const i = order[d];
        for (const o of W[i]) {
          if (sum + o.cost + rest[d + 1] >= best.all - 0.01 || ++tried > 8000) return;
          if (at.some((r) => r && clash(o, r))) continue;
          at[i] = o;
          go(d + 1, sum + o.cost);
          at[i] = null;
        }
      };
      go(0, 0);
    };
    const base = Math.max(...this.P.map((p) => p.top.y)) - 11 - h;
    for (let y = base; y > base - step; y -= 4) find(this.P.map((p, i) => places(p, i, y)));
    this.names = best.at ?? first;
    this.size = size;
    this.P.forEach((p, i) => {
      const o = this.names[i];
      p.at = [o.plate.x, o.plate.y];
      p.stem.setAttribute("d", o.line.h ? `M${px((o.line.x + 0.75 - o.plate.x) / size)} ${PLATE}V${px((o.line.h + h) / size)}` : "");
    });
    return !!best.at;
  }

  // ---- every picture. s: the state of the clock (film/clock.js, Show.step); glass: inGlass() of the rail, or null; onto: (x, y) of the telephone's page -> window, or null; strong: 0..1 for all of it
  draw(s, glass, onto, strong = 1) {
    this.drawCorners(s, glass, strong);
    this.drawCount(s, onto, strong);
  }
  // in the room they stand on the counter, where the picture's corners are; then they run up into the glass, and lie round the picture when it opens
  drawCorners(s, b, strong) {
    const { M } = this,
      { P } = s,
      seen = P <= 2 ? (s.corners ?? 0) * strong : 0;
    show(this.frame, seen);
    if (seen <= 0.004 || !M) return;
    const F = M.field,
      v = P < 1 ? R.stepBack(M, P).view : R.intoGlass(M, P - 1),
      arm = 0.92 * (s.arms ?? 1),
      out = 0.1 * (s.out ?? 0),
      e = P > 1 ? soft(part(P - 1, 0, 0.46)) : 0,
      len = b ? Math.min(30, 0.2 * b.w) : 0;
    let d = "";
    for (const [n, sx, sy] of [["TL", 1, -1], ["TR", -1, -1], ["BR", -1, 1], ["BL", 1, 1]]) {
      const at = (x, y) => R.project(v, F[n].map((q, i) => q + F.r[i] * (x - sx * out) + F.u[i] * (y - sy * out)), M.H),
        room = [at(sx * arm, 0), at(0, 0), at(0, sy * arm)],
        x = b && b.x + (sx < 0 ? b.w : 0),
        y = b && b.y + (sy > 0 ? b.h : 0),
        pic = b && [
          [x + sx * len, y],
          [x, y],
          [x, y - sy * len],
        ];
      d += room.map((q, i) => (i ? "L" : "M") + (b ? `${mix(q[0], pic[i][0], e).toFixed(2)} ${mix(q[1], pic[i][1], e).toFixed(2)}` : `${q[0].toFixed(2)} ${q[1].toFixed(2)}`)).join("");
    }
    for (const q of this.corners) q.setAttribute("d", d);
  }
  // product by product: outlines snap round the units, the name stands over the goods, the number on the rail. From P 2 on the outlines lie on the photo itself (kitchen.js) and go with it
  drawCount(s, onto, strong) {
    const { M } = this,
      t = s.marks,
      k = s.P - 2,
      key = t === null || t === undefined || !this.plan ? "" : `${Math.min(t, this.planEnd + 400).toFixed(0)} ${s.P} ${Math.min(s.land ?? -1, 1700).toFixed(0)} ${strong}`;
    if (key === this.was) return;
    this.was = key;
    if (!key) {
      for (const p of this.P) for (const e of [p.g, p.label, p.tag]) show(e, 0);
      return;
    }
    // The photo with the outlines in it comes to the screen one picture after these lines have left it: every frame was gone for the length of one picture. So they stay for the first picture of the flight
    // (and only of a flight: with less movement one is at the table at once, and no second picture follows that would take them away)
    this.flown = k > 0 ? (this.flown ?? 0) + 1 : 0;
    const gone = k > 0 ? smooth(part(k, 0, 0.14)) : 0,
      kept = k <= 0 || (this.flown === 1 && k < 0.02),
      near = s.P < 2 ? smooth(part(s.P, 1.984, 1.9996)) : 1,
      all = strong * near;
    this.P.forEach((p, i) => {
      const t0 = this.plan[i] + COUNT.unit;
      let d;
      if (p.boxes.length) {
        const units = p.boxes.map((b, j) => ({ ...b, ...D.snap(t - t0 - j * COUNT.pace) }));
        d = D.outlines(units, { marked: [...units, ...this.all.filter((b) => !p.boxes.includes(b))], solid: this.solid });
      } else {
        const q = D.snap(t - t0);
        d = !q.reach ? "" : p.hidden ? D.dashed(this.block, this.face, this.all.map((b) => D.grow(b.box, D.MARK.pad)), q.out) : this.around(p, q.out);
      }
      if (k <= 0) for (const e of p.paths) e.setAttribute("d", d);
      show(p.g, kept ? (d ? all : 0) : p.hidden ? all * (1 - gone) : 0);
      const after = this.plan[i + 1] ?? this.planEnd + 300,
        name = smooth(part(t, this.plan[i], this.plan[i] + 110)) * (this.alone ? 1 - smooth(part(t, after, after + 90)) : 1);
      show(p.label, name * all * (1 - gone));
      p.label.setAttribute("transform", `translate(${px(p.at[0])} ${px(p.at[1] - 5 * (1 - name))}) scale(${this.size})`);
      // the number: on the rail beside the paper ticket. It goes with the photo onto the telephone; when that lies still it runs straight into its row
      const seen = Math.min(p.units.length, Math.max(0, Math.floor((t - t0 - 60) / COUNT.pace) + 1));
      let a = smooth(part(t, t0 + 60, t0 + 120)) * all,
        [x, y] = [p.ticket[0] + p.w / 2, p.ticket[1]],
        size = 1;
      if (p.said !== null && p.said !== seen) p.digit.textContent = p.said = seen;
      if (onto) {
        const q = M.photo,
          z = M.page.photo,
          from = onto(z.x + ((x - q.x) / q.w) * z.w, z.y + ((y - q.y) / q.h) * z.h),
          to = onto(...onto.number(i)),
          l = (s.land ?? -1) - R.LAND.first - i * R.LAND.each,
          e = D.easeBoth(l / R.LAND.travel);
        x = mix(from[0], to[0], e);
        y = mix(from[1], to[1], e);
        size = mix(1, 0.8, smooth(k));
        a *= 1 - part(l, R.LAND.travel, R.LAND.travel + 60);
      }
      show(p.tag, a);
      p.tag.setAttribute("transform", `translate(${px(x - (p.w / 2) * size)} ${px(y - 12 * size)}) scale(${size.toFixed(3)})`);
    });
  }
}
