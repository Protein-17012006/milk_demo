// Shapes of the goods, built from measured profiles. One unit is 100 mm.
// Every vertex carries: position, normal, uv, and "aPart" = (which material, how open this spot is to light, 0..1).
import { BufferGeometry, Float32BufferAttribute } from "three";

export const PART = { LABEL: 0, METAL: 1, LID: 2, PLAIN: 3 };

export const CAN = { r: 0.375, h: 2.3 };
export const BRICK = { w: 0.5, d: 0.385, h: 1.24 };
export const TIN = { w: 0.976, d: 0.544, h: 0.784 };
export const SIZE = { can: { w: 0.75, d: 0.75, h: 2.3 }, tin: TIN, brick: BRICK }; // width, depth, height of the three shapes

class Mesher {
  constructor() { this.p = []; this.n = []; this.uv = []; this.part = []; this.i = []; }
  vertex(p, n, u, v, part, open) { this.p.push(...p); this.n.push(...n); this.uv.push(u, v); this.part.push(part, open); return this.p.length / 3 - 1; }
  quad(a, b, c, d) { this.i.push(a, b, c, a, c, d); }
  build() {
    const g = new BufferGeometry();
    g.setAttribute("position", new Float32BufferAttribute(this.p, 3));
    g.setAttribute("normal", new Float32BufferAttribute(this.n, 3));
    g.setAttribute("uv", new Float32BufferAttribute(this.uv, 2));
    g.setAttribute("aPart", new Float32BufferAttribute(this.part, 2));
    g.setIndex(this.i);
    return g;
  }
}

// Normals of a profile line (r, y), smooth inside one run.
function profileNormals(run) {
  return run.map((_, k) => {
    const a = run[Math.max(0, k - 1)], b = run[Math.min(run.length - 1, k + 1)];
    const dr = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dr, dy) || 1;
    return [dy / l, -dr / l];
  });
}

// Turns runs of [r, y, open] around the upright axis. u = 0.5 faces the front (+z).
function lathe(m, run, part, seg, v0 = 0, v1 = 1) {
  const nrm = profileNormals(run), y0 = run[0][1], y1 = run[run.length - 1][1];
  const rows = run.map(([r, y, open = 1], k) => {
    const row = [];
    for (let s = 0; s <= seg; s++) {
      const u = s / seg, a = (u - 0.5) * Math.PI * 2, sn = Math.sin(a), cs = Math.cos(a), [nr, ny] = nrm[k];
      row.push(m.vertex([r * sn, y, r * cs], [nr * sn, ny, nr * cs], u, v0 + (v1 - v0) * ((y - y0) / (y1 - y0 || 1)), part, open));
    }
    return row;
  });
  for (let k = 0; k + 1 < rows.length; k++) for (let s = 0; s < seg; s++) m.quad(rows[k][s], rows[k][s + 1], rows[k + 1][s + 1], rows[k + 1][s]);
}

// A tall crisps can: seamed metal foot, paper wrap, metal bead, milky snap-on lid with a stacking ring.
export function canGeometry(seg = 72) {
  const m = new Mesher();
  lathe(m, [[0, 0.05, 0.5], [0.3, 0.05, 0.5], [0.334, 0.044, 0.5], [0.344, 0.014, 0.7], [0.352, 0.003, 0.8], [0.362, 0, 0.8], [0.373, 0.004, 0.9], [0.3805, 0.013, 1], [0.3825, 0.026, 1], [0.3795, 0.038, 0.9], [0.3725, 0.045, 0.6]], PART.METAL, seg);
  lathe(m, [[0.3705, 0.045, 0.55], [0.37, 0.058, 0.8], [0.37, 0.1, 1], [0.37, 0.6, 1], [0.37, 1.2, 1], [0.37, 1.8, 1], [0.37, 2.13, 1], [0.37, 2.18, 0.86], [0.3702, 2.205, 0.6]], PART.LABEL, seg);
  lathe(m, [[0.3705, 2.203, 0.55], [0.3785, 2.207, 0.8], [0.3822, 2.217, 1], [0.379, 2.228, 0.7], [0.374, 2.233, 0.45]], PART.METAL, seg);
  lathe(m, [[0.38, 2.232, 0.6], [0.3885, 2.2335, 0.8], [0.3905, 2.238, 1], [0.3905, 2.262, 1], [0.39, 2.28, 1], [0.3875, 2.2905, 1], [0.382, 2.298, 1], [0.374, 2.301, 1], [0.364, 2.3005, 1], [0.357, 2.297, 1], [0.352, 2.29, 0.85], [0.3475, 2.2835, 0.72], [0.34, 2.281, 0.78], [0.325, 2.2805, 0.92], [0.262, 2.2805, 1], [0.246, 2.2799, 1], [0.228, 2.2787, 1], [0.21, 2.278, 1], [0.12, 2.278, 1], [0, 2.278, 1]], PART.LID, seg);
  return m.build();
}

// Outline of a rectangle with round corners: points with their normal and their way around (0..1), starting in the middle of the back.
function roundRect(w, d, r, cs) {
  const pts = [], hw = w / 2 - r, hd = d / 2 - r;
  const corner = (cx, cz, from) => { for (let k = 0; k <= cs; k++) { const a = from + (k / cs) * (Math.PI / 2); pts.push([cx + r * Math.sin(a), cz + r * Math.cos(a), Math.sin(a), Math.cos(a)]); } };
  pts.push([0, -d / 2, 0, -1]);
  corner(-hw, -hd, Math.PI); corner(-hw, hd, Math.PI * 1.5); corner(hw, hd, 0); corner(hw, -hd, Math.PI / 2);
  pts.push([0, -d / 2, 0, -1]);
  let len = 0; const way = [0];
  for (let k = 1; k < pts.length; k++) { len += Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]); way.push(len); }
  return pts.map((p, k) => [...p, way[k] / len]);
}

// An upright block with soft edges: sides in one wrap (v 0..vSide), the top in its own corner of the picture.
function block(m, { w, d, h, r, bevel, cs = 4, part = PART.LABEL, y = 0, vSide = 1, top = null, bottom = true }) {
  const ring = roundRect(w, d, r, cs), b = bevel;
  const prof = [];
  for (let k = 0; k <= 3; k++) { const a = (k / 3) * (Math.PI / 2); prof.push([b * (1 - Math.sin(a)), b * (1 - Math.cos(a)), Math.sin(a), -Math.cos(a), 0.7 + 0.1 * k]); }
  for (let k = 0; k <= 3; k++) { const a = (k / 3) * (Math.PI / 2); prof.push([b * (1 - Math.cos(a)), h - b * (1 - Math.sin(a)), Math.cos(a), Math.sin(a), 1]); }
  const rows = prof.map(([inset, py, nh, ny, open]) => ring.map(([x, z, nx, nz, u]) => m.vertex([x - nx * inset, y + py, z - nz * inset], [nx * nh, ny, nz * nh], u, vSide * (py / h), part, open)));
  for (let k = 0; k + 1 < rows.length; k++) for (let s = 0; s + 1 < ring.length; s++) m.quad(rows[k][s], rows[k][s + 1], rows[k + 1][s + 1], rows[k + 1][s]);
  const cap = (py, ny, inset, uv) => {
    const c = m.vertex([0, y + py, 0], [0, ny, 0], ...uv(0, 0), part, 1);
    const e = ring.map(([x, z, nx, nz]) => m.vertex([x - nx * inset, y + py, z - nz * inset], [0, ny, 0], ...uv(x - nx * inset, z - nz * inset), part, 1));
    for (let s = 0; s + 1 < e.length; s++) ny > 0 ? m.i.push(c, e[s], e[s + 1]) : m.i.push(c, e[s + 1], e[s]);
  };
  const flat = top || ((x, z) => [0.5 + x / w, vSide * (0.5 + z / d)]);
  cap(h, 1, b, flat);
  if (bottom) cap(0, -1, b, flat);
}

// A small milk brick: slightly soft edges, the folded seam lying on the top.
export function brickGeometry() {
  const m = new Mesher(), { w, d, h } = BRICK;
  const top = (x, z) => [0.02 + 0.46 * (x / w + 0.5), 0.98 - 0.2 * (z / d + 0.5)];
  block(m, { w, d, h, r: 0.016, bevel: 0.014, vSide: 0.75, top });
  const fin = new Mesher();
  block(fin, { w: w * 0.985, d: 0.085, h: 0.011, r: 0.004, bevel: 0.003, cs: 2, top: (x, z) => [0.52 + 0.44 * (x / w + 0.5), 0.86 + z * 0.5] });
  const base = m.p.length / 3, tilt = 0.035;
  for (let k = 0; k < fin.p.length; k += 3) {
    const x = fin.p[k], y = fin.p[k + 1], z = fin.p[k + 2] + 0.03;
    m.p.push(x, h + y - 0.001 + z * tilt, z); m.n.push(fin.n[k], fin.n[k + 1], fin.n[k + 2]);
  }
  m.uv.push(...fin.uv); m.part.push(...fin.part); m.i.push(...fin.i.map((v) => v + base));
  return m.build();
}

export function blockGeometry(o) { const m = new Mesher(); block(m, { part: PART.PLAIN, ...o }); return m.build(); }
export function latheGeometry(runs, seg = 48) { const m = new Mesher(); for (const [run, part] of runs) lathe(m, run, part, seg); return m.build(); }
export { Mesher, roundRect };
