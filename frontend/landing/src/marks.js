// The site's own mark where no whole reading runs: through the eye of the camera, in the first short reading, for people who want less movement, and on photos.
// Its geometry and rules are scan/signs.js: no line crosses another one; closed and orange means counted, four open red corners nothing there,
// a dashed line in the colour of the writing: the camera cannot see that place. The count stands on the rail beside the product's paper ticket.
import * as D from "./scan/signs.js";

const NS = "http://www.w3.org/2000/svg",
  M = D.MARK,
  make = (name, more, into) => {
    const e = document.createElementNS(NS, name);
    for (const k of Object.keys(more)) e.setAttribute(k, more[k]);
    into?.append(e);
    return e;
  };
export const kindOf = (count) => (count === null ? "unseen" : count ? "seen" : "none"),
  widthOf = (count) => Math.max(M.tag, 14 + 10 * String(count ?? 0).length);

// What there is to mark in the picture as it is now: per product its boxes from the left and from the front, the block of an empty or a covered place, the place of its tag.
export function lookAt(shop, result) {
  const L = shop.layout,
    t = shop.tickets,
    see = shop.eye,
    room = Math.min(...t.slice(1).map((n, i) => n[0] - t[i][0] - t[i][2])),
    near = room < M.tag + 9 ? room - 4 - M.tag : 5,
    a = see(-2, 0, 1.4),
    b = see(2, 0, 1.4),
    slope = (b[1] - a[1]) / (b[0] - a[0]);
  return shop.model.products.map((_, k) => {
    const count = result[k],
      w = widthOf(count),
      cx = t[k][0] + t[k][2] + near + w / 2,
      units =
        count === null
          ? []
          : shop.model
              .onShelf(k)
              .sort((p, q) => p.lane - q.lane || p.row - q.row)
              .map((u) => ({ unit: u, box: shop.boxOf(u) }));
    return {
      k,
      count,
      kind: kindOf(count),
      units,
      block: count ? null : shop.blockOf(k),
      w,
      spot: { x: cx - w / 2, y: t[k][1] + t[k][3] / 2 + slope * (cx - t[k][0] - t[k][2] / 2) - M.tag / 2 },
      zone: L.zones[k],
    };
  });
}

export class Marks {
  constructor(svg) {
    this.svg = svg;
    this.groups = [];
  }
  clear() {
    this.svg.replaceChildren();
    this.groups = [];
  }
  get on() {
    return this.groups.length > 0;
  }
  start(shop, result) {
    this.clear();
    this.shop = shop;
    this.result = result;
    this.groups = result.map((count) => {
      const kind = kindOf(count),
        g = make("g", { class: "mark " + kind }, this.svg),
        cap = kind === "unseen" ? "butt" : "square",
        hair = make("path", { class: "hair", "stroke-linecap": cap }, g),
        line = make("path", { class: "line", "stroke-linecap": cap }, g),
        w = widthOf(count);
      const tag = make("g", { class: "tag " + kind }),
        t = make("text", { x: w / 2, y: 17.7, "text-anchor": "middle" });
      tag.append(make("rect", { class: "halo", x: -0.5, y: -0.5, width: w + 1, height: M.tag + 1, rx: 2.5 }), make("rect", { width: w, height: M.tag, rx: 2 }), t);
      t.textContent = count === null ? "–" : count;
      return { g, hair, line, tag, t };
    });
    for (const e of this.groups) this.svg.append(e.tag);
    this.place();
  }
  place() {
    this.at = lookAt(this.shop, this.result);
  }
  // since(k, n): milliseconds since the n-th unit of product k was met (below 0: not yet; the block of an empty place counts as one unit); line, tag: how strong its lines and its tag are
  draw(since, line, tag) {
    const { at } = this,
      face = D.faceOfBlock(...this.shop.cardboard),
      hid = at.find((p) => p.kind === "unseen"),
      solid = [hid ? D.besideDashes(hid.block, face) : face],
      s = at.map((p) => (p.block ? [0] : p.units).map((_, n) => D.snap(since(p.k, n)))),
      up = at.flatMap((p) => p.units.map((u, n) => ({ box: u.box, ...s[p.k][n] }))).filter((u) => u.reach > 0),
      rest = at.flatMap((p) => p.units.filter((_, n) => !s[p.k][n].reach).map((u) => u.box));
    at.forEach((p, k) => {
      const e = this.groups[k],
        own = p.units.map((u) => up.find((q) => q.box === u.box)).filter(Boolean),
        z = s[k][0];
      let d = "";
      if (p.block && z.reach > 0)
        d =
          p.kind === "none"
            ? D.outline(
                D.grow(p.block, M.pad + z.out),
                [...up.filter((u) => D.byDepth(u.box, p.block) > 0).map((u) => D.grow(u.box, M.pad)), ...solid.filter((q) => D.byDepth(q, p.block) > 0)],
                0.5,
              )
            : D.dashed(p.block, face, [...up.map((u) => D.grow(u.box, M.pad)), ...rest.map((b) => D.grow(b, -7))], z.out);
      else if (own.length) d = D.outlines(own, { marked: up, bodies: rest, solid });
      if (e.d !== d) {
        e.d = d;
        e.hair.setAttribute("d", d);
        e.line.setAttribute("d", d);
      }
      const a = line(k),
        b = tag(k);
      if (e.a !== a) {
        e.a = a;
        e.g.style.opacity = a.toFixed(3);
      }
      if (e.b !== b) {
        e.b = b;
        e.tag.style.opacity = b.toFixed(3);
        e.tag.style.visibility = b > 0 ? "visible" : "hidden";
      }
      const m = `translate(${p.spot.x.toFixed(1)} ${p.spot.y.toFixed(1)})`;
      if (e.m !== m) {
        e.m = m;
        e.tag.setAttribute("transform", m);
      }
    });
  }
  // Through the eye of the camera: one product after the other is counted by the clock and stays counted. t: seconds since it began. Returns whether it goes on.
  count(t) {
    let from = 0.12;
    const begin = [],
      step = [],
      done = [];
    this.at.forEach((p, k) => {
      const n = Math.max(1, p.units.length);
      begin[k] = from;
      step[k] = Math.min(0.055, 0.2 / n);
      done[k] = from + step[k] * (n - 1) + 0.16;
      from = done[k] + 0.14;
    });
    this.draw(
      (k, n) => (t - begin[k] - n * step[k]) * 1000,
      (k) => 1 - 0.55 * D.clamp((t - done[k] - 0.14) / 0.2),
      (k) => D.clamp((t - done[k] + 0.03) / 0.1),
    );
    return t < from + 0.3;
  }
  // All at once, for people who want less movement.
  still(alpha) {
    this.draw(
      () => 1e3,
      () => alpha,
      () => alpha,
    );
  }
}

// The same marks on a photo. shot: { at (what lookAt said, counted from the corner of the photo), face }; news: the products it is about; scale: photo pixels per pixel of the picture; k: photo pixels per pixel of the page; ms: how long ago the marks snapped on
export function markPhoto(c, { at, face }, scale, k, size, color, news, ms = 1e4) {
  const q = k / scale,
    { reach, out } = D.snap(ms),
    all = at.flatMap((p) => p.units.map((u) => ({ box: u.box, reach, out, own: news.includes(p.k) }))),
    mine = all.filter((u) => u.own),
    rest = all.filter((u) => !u.own).map((u) => u.box);
  c.save();
  c.scale(scale, scale);
  c.lineCap = "square";
  c.lineJoin = "miter";
  const trace = (d, stroke, dash) => {
    const path = new Path2D(d);
    c.setLineDash(dash ? [5 * q, 4 * q] : []);
    c.lineCap = dash ? "butt" : "square";
    c.strokeStyle = color.hair;
    c.lineWidth = 4 * q * size;
    c.stroke(path);
    c.strokeStyle = stroke;
    c.lineWidth = (dash ? 1.5 : 2) * q * size;
    c.stroke(path);
    c.setLineDash([]);
  };
  const hid = at.find((p) => p.kind === "unseen" && news.includes(p.k));
  if (mine.length) trace(D.outlines(mine, { marked: mine, bodies: rest, solid: [hid ? D.besideDashes(hid.block, face) : face], gap: M.gap * q }), color.mark);
  for (const p of at)
    if (news.includes(p.k) && p.block)
      p.kind === "none"
        ? trace(
            D.outline(
              D.grow(p.block, M.pad + out),
              [face].filter((f) => D.byDepth(f, p.block) > 0),
              0.5,
            ),
            color.corners,
          )
        : trace(D.dashed(p.block, face, [...mine.map((u) => D.grow(u.box, M.pad)), ...rest.map((b) => D.grow(b, -7))], out), color.ink, true);
  if (ms < 130) {
    c.restore();
    return;
  } // the lines first, then the number
  c.textAlign = "center";
  c.textBaseline = "alphabetic";
  for (const p of at)
    if (news.includes(p.k)) {
      const w = p.w * q * size,
        h = M.tag * q * size,
        x = p.spot.x + (p.w - w) / 2,
        y = p.spot.y + (M.tag - h) / 2;
      c.fillStyle = color.hair;
      c.beginPath();
      c.roundRect(x - q, y - q, w + 2 * q, h + 2 * q, 3 * q);
      c.fill();
      c.fillStyle = p.kind === "unseen" ? color.page : p.kind === "none" ? color.none : color.tag;
      c.beginPath();
      c.roundRect(x, y, w, h, 2 * q);
      c.fill();
      if (p.kind === "unseen") {
        c.strokeStyle = color.ink;
        c.lineWidth = 1.5 * q;
        c.setLineDash([4 * q, 3 * q]);
        c.strokeRect(x, y, w, h);
        c.setLineDash([]);
      }
      c.fillStyle = p.kind === "unseen" ? color.ink : "#fff";
      c.font = `700 ${16 * q * size}px "Mona Sans"`;
      c.fillText(p.count === null ? "–" : p.count, x + w / 2, y + 17.6 * q * size);
    }
  c.restore();
}
