// Reads the packs of assets/packs: shapes (whole numbers, differences, bytes apart, deflated) and pictures (.webp or .avif). No library needed.
import * as THREE from "three";

const inflate = async (bytes) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());

export class Pack {
  // from: an address (also data:) or an ArrayBuffer
  static async open(from) {
    const all = from instanceof ArrayBuffer ? from : await (await fetch(from)).arrayBuffer(), b = new Uint8Array(all), v = new DataView(all); if (v.getUint32(0) !== 0x474f4931) throw new Error("not a pack");
    const n = v.getUint32(4, true), p = new Pack(); p.head = JSON.parse(new TextDecoder().decode(await inflate(b.subarray(8, 8 + n)))); p.at = 8 + n; p.bytes = b; p.raw = await inflate(b.subarray(p.at, p.at + p.head.raw[0])); return p;
  }
  numbers([at, n, c, bits], out = new Int32Array(n * c)) {
    const wide = bits > 8, len = n * c, r = this.raw; for (let e = 0, k = 0; e < c; e++) { let was = 0; for (let i = 0; i < n; i++, k++) { const z = r[at + k] | (wide ? r[at + k + len] << 8 : 0); was += (z >> 1) ^ -(z & 1); out[i * c + e] = was; } } return out;
  }
  // The corners of a shape as plain arrays: P places (page units), N directions, U and V pictures, M material, R thickness, I triangles
  arrays(name) {
    const h = this.head.s[name]; if (!h) return null; const full = 2 ** (h.pos - 1) - 1, P = Float32Array.from(this.numbers(h.P), (v, i) => (v / full) * h.half + h.mid[i % 3]), o = h.N && this.numbers(h.N), N = o && new Float32Array(h.n * 3), f = 2 ** (h.nor - 1) - 1;
    if (o) for (let i = 0; i < h.n; i++) { let x = o[2 * i] / f, z = o[2 * i + 1] / f; const y = 1 - Math.abs(x) - Math.abs(z); if (y < 0) [x, z] = [(1 - Math.abs(z)) * (x < 0 ? -1 : 1), (1 - Math.abs(x)) * (z < 0 ? -1 : 1)]; const l = Math.sqrt(x * x + y * y + z * z) || 1; N[3 * i] = x / l; N[3 * i + 1] = y / l; N[3 * i + 2] = z / l; }
    const code = this.numbers(h.I), I = new Uint16Array(code.length); let top = 0; for (let i = 0; i < code.length; i++) { I[i] = top - code[i]; if (code[i] === 0) top++; }
    const k = 2 ** h.uv - 1, uv = (a) => a && Float32Array.from(this.numbers(a), (v) => v / k); return { n: h.n, P, N, U: uv(h.U), V: uv(h.V), M: h.M && Uint8Array.from(this.numbers(h.M)), R: h.R && Float32Array.from(this.numbers(h.R), (v) => v / 4096), C: h.C && Uint8Array.from(this.numbers(h.C)), D: h.D && Uint8Array.from(this.numbers(h.D)), I, head: h };
  }
  // any bytes that lie in the pack as they were: an ArrayBuffer of its own
  async file(name) { const [at, n, whole] = this.head.f[name], b = this.bytes.slice(this.at + at, this.at + at + n); return (n === whole ? b : await inflate(b)).buffer; }
  // A picture is a .webp or an .avif, whatever lies in this pack: "RIFF" or the size of a box says which (avif.js chooses the kind of pack)
  async picture(name, up = false) {
    const at = this.head.i[name];
    if (!at) return null;
    const b = this.bytes.subarray(this.at + at[0], this.at + at[0] + at[1]),
      type = b[0] === 0x52 ? "image/webp" : "image/avif";
    return createImageBitmap(new Blob([b], { type }), { premultiplyAlpha: "none", colorSpaceConversion: "none", ...(up ? { imageOrientation: "flipY" } : {}) });
  }
  async texture(name, { srgb = false, repeat = false, sharp = 8, mips = true, up = false } = {}) { // up: first row at the bottom
    const im = await this.picture(name, up); if (!im) return null; const t = new THREE.Texture(im); t.flipY = false; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; if (repeat) t.wrapS = THREE.RepeatWrapping; t.anisotropy = sharp; t.generateMipmaps = mips; t.minFilter = mips ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter; t.needsUpdate = true; return t;
  }
}

const S16 = (a, k = 32767, step = 3) => { const n = a.length / step, out = new Int16Array(n * 4); for (let i = 0; i < n; i++) for (let e = 0; e < step; e++) out[4 * i + e] = Math.max(-32767, Math.min(32767, Math.round(a[step * i + e] * k))); return out; };
// Whole numbers again, as the graphics card likes them (8 bytes a place, 8 a direction). size: the shaders multiply the places by it (uSize); 8 units are enough for everything on the counter, one step is then 0.02 mm.
export const SIZE = 8, FAR = 32;
export function toGeometry({ P, N, U, V, M, R, I }, size = SIZE) {
  const g = new THREE.BufferGeometry(); g.userData.size = size; g.setAttribute("position", new THREE.BufferAttribute(S16(P, 32767 / size), 4, true)); g.setAttribute("normal", new THREE.BufferAttribute(S16(N), 4, true)); const u16 = (a) => Uint16Array.from(a, (v) => Math.max(0, Math.min(65535, Math.round(v * 65535))));
  if (U) g.setAttribute("uv", new THREE.BufferAttribute(u16(U), 2, true)); if (V) g.setAttribute("uv2", new THREE.BufferAttribute(u16(V), 2, true));
  if (M || R) { const n = P.length / 3, a = new Uint8Array(n * 4); for (let i = 0; i < n; i++) { a[4 * i] = M ? M[i] : 0; a[4 * i + 1] = R ? Math.min(255, Math.round(R[i] * 1275)) : 0; } g.setAttribute("aMat", new THREE.BufferAttribute(a, 4, false)); }
  g.setIndex(new THREE.BufferAttribute(I, 1)); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e4); return g;
}

// A mesh whose light is finished: position, uv, color and color_1 (day and night) as they are, page units. No directions, no material numbers
export function plainGeometry({ P, U, C, D, I }) {
  const g = new THREE.BufferGeometry(), n = P.length / 3; g.setAttribute("position", new THREE.BufferAttribute(P, 3)); if (U) g.setAttribute("uv", new THREE.BufferAttribute(U, 2));
  for (const [name, a] of [["color", C], ["color_1", D]]) if (a) g.setAttribute(name, new THREE.BufferAttribute(a, a.length / n, true)); g.setIndex(new THREE.BufferAttribute(I, 1)); return g;
}

// The three shapes of a package: a as it is, b and c turned (the lid on its own) and dented. Returns three geometries.
export function threeShapes(pack, name) {
  const a = pack.arrays(name),
    h = a.head,
    lid = pack.numbers(h.lid),
    step = h.half / (2 ** (h.pos - 1) - 1),
    out = [toGeometry(a)];
  h.turns.forEach(([body, top], k) => {
    const p = pack.numbers(h.moved[k][0]),
      n = pack.numbers(h.moved[k][1]),
      P = new Float32Array(a.n * 3),
      N = new Float32Array(a.n * 3),
      [c0, s0, c1, s1] = [Math.cos(body), Math.sin(body), Math.cos(top), Math.sin(top)];
    // plain numbers and no small arrays: this runs for every corner of every package while the page starts
    for (let i = 0; i < a.n; i++) {
      const e = 3 * i,
        c = lid[i] ? c1 : c0,
        s = lid[i] ? s1 : s0,
        x = a.P[e] + p[e] * step,
        z = a.P[e + 2] + p[e + 2] * step,
        u = a.N[e] + n[e] / 511,
        v = a.N[e + 1] + n[e + 1] / 511,
        w = a.N[e + 2] + n[e + 2] / 511,
        l = Math.sqrt(u * u + v * v + w * w) || 1;
      P[e] = x * c + z * s;
      P[e + 1] = a.P[e + 1] + p[e + 1] * step;
      P[e + 2] = z * c - x * s;
      N[e] = (u * c + w * s) / l;
      N[e + 1] = v / l;
      N[e + 2] = (w * c - u * s) / l;
    }
    out.push(toGeometry({ ...a, P, N }));
  });
  return out;
}
