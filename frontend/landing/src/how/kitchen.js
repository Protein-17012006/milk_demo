// How it works, step three: the telephone on the kitchen table, a scene of its own in place of the shop (look().scene), drawn by the page's own renderer. The light is finished and lies in the pictures and in the
// colours of the corners: shown as it is, day and night mixed by the page's number.
// The telephone's page is film/phone-page.js, the same as in the closing. It is painted twice, without its numbers and with them (a whole page takes 20 to 40 ms, never while something moves); which row shows which of
// the two is a number for each row. The photo on it is the camera's own, through the same sums as behind the lens (lens.js).
import { CanvasTexture, Group, LinearFilter, LinearMipmapLinearFilter, Mesh, NoColorSpace, RawShaderMaterial, Scene, GLSL3, DoubleSide, Vector3, Vector4 } from "three";
import * as R from "../film/rail.js";
import * as T from "../film/phone-page.js";
import { plainGeometry } from "../three/pack.js";
import { flat } from "../three/stage.js";
import { U } from "../three/light.js";
import { MULTIPLY, NO_EDGE, PHOTO, VEIL } from "./lens.js";

const val = (value) => ({ value }),
  { smooth, part } = R,
  SCALE = 2; // points of the telephone's page for each of its pixels
const VERT = "in vec3 position; in vec2 uv; uniform mat4 projectionMatrix, modelViewMatrix; out vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  EDGE = "in vec3 position; in vec4 color, color_1; uniform float uNight; uniform mat4 projectionMatrix, modelViewMatrix; out vec3 vColor; void main() { vColor = mix(color.rgb, color_1.rgb, uNight); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }";
const SURFACE = "precision highp float; uniform sampler2D uDay, uDark; uniform float uNight; in vec2 vUv; out vec4 color; void main() { color = vec4(mix(texture(uDay, vUv).rgb, texture(uDark, vUv).rgb, uNight), 1.0); }",
  METAL = "precision highp float; in vec3 vColor; out vec4 color; void main() { color = vec4(vColor, 1.0); }";
// the screen: ground (exactly the page colour), page without or with numbers, the photo with its outlines, what the glass mirrors, round corners
const SCREEN =
  "precision highp float; in vec2 vUv; out vec4 color;\n" +
  PHOTO +
  /* glsl */ `
uniform sampler2D uBare, uFull, uBareDark, uFullDark, uSeen, uNone, uShine; uniform vec4 uBox, uRows; uniform float uThere[6], uWhen, uText, uFar, uGlare, uBend; uniform vec3 uMark, uGone, uHair;
void main() {
  vec2 q = vUv * vec2(390.0, 858.0), foot = fwidth(q); float row = floor((q.y - uRows.x) / uRows.y), there = q.y < uRows.x ? uWhen : row < 6.0 ? uThere[int(row)] : 1.0;
  vec3 bare = mix(texture(uBare, vUv).rgb, texture(uBareDark, vUv).rgb, uNight), full = mix(texture(uFull, vUv).rgb, texture(uFullDark, vUv).rgb, uNight), c = mix(uPage, mix(bare, full, there), uText);
  vec2 uv = (q - uBox.xy) / uBox.zw, e = min(q - uBox.xy, uBox.xy + uBox.zw - q) / max(foot, vec2(1e-5)); float on = clamp(min(e.x, e.y) + 0.5, 0.0, 1.0);
  if (on > 0.0) {
    vec3 p = photoAt(uv, uBox.z / uBox.w, uBend, 1.0), a = texture(uSeen, uv).rgb, b = texture(uNone, uv).rgb; // red: the lines as they lie on the photo when it fills the window, green: the paler line round them, blue: the lines for the small photo
    p = mix(p, uHair, max(a.g, b.g) * mix(0.94, 0.72, uNight) * (1.0 - uFar)); p = mix(p, uMark, mix(a.r, a.b * 0.9, uFar)); p = mix(p, uGone, mix(b.r, b.b * 0.9, uFar)); c = mix(c, p, on);
  }
  c = 1.0 - (1.0 - c) * (1.0 - texture(uShine, vUv).rgb * uGlare);
  vec2 r = abs(q - vec2(195.0, 429.0)) - vec2(195.0, 429.0) + 46.0; float round_ = length(max(r, 0.0)) - 46.0, shape = clamp(0.5 - round_ / max(max(foot.x, foot.y), 1e-5), 0.0, 1.0);
  color = vec4(c, 1.0) * shape;
}`;
const raw = (vertexShader, fragmentShader, uniforms, more) => new RawShaderMaterial({ glslVersion: GLSL3, side: DoubleSide, vertexShader, fragmentShader, uniforms, ...more });
const mesh = (g, m, order) => {
  const o = new Mesh(g, m);
  o.frustumCulled = false;
  o.renderOrder = order;
  return o;
};
const blank = () => {
  const c = document.createElement("canvas");
  c.width = c.height = 2;
  const g = c.getContext("2d");
  g.fillRect(0, 0, 2, 2);
  return c;
};
// a canvas as a picture of the card, first row on top, colours as they are
const picture = (canvas, sharp) => {
  const t = new CanvasTexture(canvas);
  t.flipY = false;
  t.colorSpace = NoColorSpace;
  t.minFilter = LinearMipmapLinearFilter;
  t.magFilter = LinearFilter;
  t.anisotropy = sharp;
  return t;
};
const rgb = (hex) => [1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16) / 255),
  COLOURS = { uMark: ["#f0630f", "#ff7a2b"], uGone: ["#a01a24", "#ff9a94"], uHair: ["#ffffff", "#101b2f"] };

export class Kitchen {
  constructor(stage, lens) {
    this.stage = stage;
    this.lens = lens;
    this.scene = new Scene();
    this.group = new Group();
    this.scene.add(this.group);
    this.empty = picture(blank(), 1);
    this.u = {
      uBare: val(this.empty), uFull: val(this.empty), uBareDark: val(this.empty), uFullDark: val(this.empty), uSeen: val(this.empty), uNone: val(this.empty), uShine: val(this.empty),
      uBox: val(new Vector4()), uRows: val(new Vector4()), uThere: val([0, 0, 0, 0, 0, 0]), uWhen: val(0), uText: val(0), uFar: val(0), uGlare: val(0), uBend: val(R.BEND),
      uMark: val(new Vector3()), uGone: val(new Vector3()), uHair: val(new Vector3()), uNight: U.uNight, uPage: U.uPage, uDay: lens.day, uDark: lens.dark,
    };
    this.stay = val(1);
    this.edges = val(new Vector4(...NO_EDGE));
    this.pages = [null, null]; // by day, by night: { key, bare, full }
    this.lines = null;
  }
  // once per arrangement: the pictures come one after the other, breathe() between them
  async build(pack, { floor, narrow }, breathe) {
    const sharp = this.stage.anisotropy,
      tex = (n) => pack.texture(n, { sharp });
    this.tex = {};
    for (const n of ["ban-day", "ban-night", ...(narrow ? [] : ["coc-day", "coc-night"]), "soi-day"]) {
      this.stage.gl.initTexture((this.tex[n] = await tex(n)));
      await breathe();
    }
    const T_ = this.tex,
      of = (n) => raw(VERT, SURFACE, { uDay: val(T_[n + "-day"]), uDark: val(T_[n + "-night"]), uNight: U.uNight }),
      add = (name, m, order) => {
        const a = pack.arrays(name);
        if (a) this.group.add(mesh(plainGeometry(a), m, order));
      };
    this.u.uShine.value = T_["soi-day"];
    add("table", of("ban"), 0);
    if (!narrow) add("mug", of("coc"), 0); // on a phone the mug is outside the picture
    add("telephone", raw(EDGE, METAL, { uNight: U.uNight }), 0);
    await breathe();
    // table, mug and body of the telephone come softly and run out where words stand; the screen itself is there from the first moment, because it is the page
    const veil = flat("precision highp float; in vec2 vUv; out vec4 color; uniform vec2 uSize;\n" + VEIL + "void main() { color = vec4(stays(vec2(vUv.x, 1.0 - vUv.y) * uSize)); }", { uSize: this.lens.size, uStay: this.stay, uEdges: this.edges }, MULTIPLY).s.children[0];
    veil.renderOrder = 5;
    this.scene.add(veil);
    add("screen", raw(VERT, SCREEN, this.u, { transparent: true, premultipliedAlpha: true }), 6);
    this.group.position.y = floor + 1.05;
    this.group.updateMatrixWorld(true);
  }
  // ---- what is painted, one piece at a time
  // The telephone's page for these numbers and words, by day (0) or by night (1); full: with its numbers, or still without them
  paint(side, full, { page, counts, when, pics }) {
    const c = document.createElement("canvas");
    c.width = T.W * SCALE;
    c.height = T.H * SCALE;
    T.paint(c, { page, counts, when, pics, night: side, show: { photo: 0, when: full ? 1 : 0, number: () => (full ? 1 : 0) } });
    const t = picture(c, this.stage.anisotropy);
    this.stage.gl.initTexture(t);
    return t;
  }
  page(side, pages) {
    const was = this.pages[side];
    this.pages[side] = pages;
    if (was && was !== pages) for (const t of [was.bare, was.full]) t?.dispose();
    const [a, b] = this.pages,
      u = this.u;
    u.uBare.value = (a ?? b)?.bare ?? this.empty;
    u.uFull.value = (a ?? b)?.full ?? this.empty;
    u.uBareDark.value = (b ?? a)?.bare ?? this.empty;
    u.uFullDark.value = (b ?? a)?.full ?? this.empty;
  }
  // the outlines on the photo, in three strengths at once (one colour of the picture each): the page and the telephone need them thin with a paler line round them, the small photo thicker
  draw(paths, q) {
    const ratio = Math.min(2, this.stage.most),
      one = (d) => {
        const c = document.createElement("canvas"),
          g = c.getContext("2d");
        c.width = Math.round(q.w * ratio);
        c.height = Math.round(q.h * ratio);
        g.fillRect(0, 0, c.width, c.height);
        g.globalCompositeOperation = "lighter";
        g.setTransform(c.width / q.w, 0, 0, c.height / q.h, (-q.x * c.width) / q.w, (-q.y * c.height) / q.h);
        const p = new Path2D(d);
        for (const [colour, width, cap] of [["#f00", 2, "butt"], ["#0f0", 4, "square"], ["#00f", q.w < 600 ? 2.4 : 3.9, "butt"]]) {
          g.strokeStyle = colour;
          g.lineWidth = width;
          g.lineCap = cap;
          g.stroke(p);
        }
        const t = picture(c, this.stage.anisotropy);
        this.stage.gl.initTexture(t);
        return t;
      };
    if (this.lines) for (const t of this.lines) t.dispose();
    this.lines = [one(paths.seen), one(paths.none)];
    [this.u.uSeen.value, this.u.uNone.value] = this.lines;
  }
  // ---- every picture. k: from the photo (0) to the telephone on the table (1); land: ms since it lies still, or null; at: the counts are there. Returns whether anything is different
  set(M, k, land) {
    const u = this.u,
      night = U.uNight.value,
      z = M.page,
      L = R.LAND,
      l = land ?? -1,
      end = L.first + 5 * L.each + L.travel,
      e = R.edges(M, 2 + k);
    u.uBox.value.set(z.photo.x, z.photo.y, z.photo.w, z.photo.h);
    u.uRows.value.set(z.rows, z.row, 0, 0);
    for (let i = 0; i < 6; i++) u.uThere.value[i] = smooth(part(l - L.first - i * L.each, L.travel - 20, L.travel + 80));
    u.uWhen.value = smooth(part(l, end - 40, end - 40 + L.time)); // the time of the reading comes last
    u.uText.value = smooth(part(k, 0.17, 0.46));
    u.uFar.value = smooth(part(k, 0.02, 0.6));
    u.uGlare.value = smooth(part(k, 0.3, 0.85)) * (1 - night);
    for (const [n, [a, b]] of Object.entries(COLOURS)) u[n].value.set(...rgb(a).map((v, i) => v + (rgb(b)[i] - v) * night));
    this.stay.value = R.cover(k);
    this.edges.value.set(e.top ?? NO_EDGE[0], e.top === null ? 1 : e.soft, e.left ?? NO_EDGE[2], e.left === null ? 1 : 40);
    this.lens.size.value.set(this.stage.w, this.stage.h);
    const key = [l < 0 ? -1 : Math.min(l, end + 400).toFixed(0), k.toFixed(5), night.toFixed(4)].join();
    if (key === this.was) return false;
    this.was = key;
    return true;
  }
  // the middle of the i-th number on the telephone's page
  number(M, i) {
    return T.numberAt(M.page, i);
  }
  // the shelf is arranged anew (wide, narrow): give the card its memory back
  dispose() {
    for (const t of [...Object.values(this.tex ?? {}), ...this.pages.flatMap((p) => (p ? [p.bare, p.full] : [])), ...(this.lines ?? [])]) t?.dispose();
    this.scene.traverse((o) => {
      o.geometry?.dispose();
      o.material?.dispose();
    });
  }
  // the graphics were away: what was painted belongs to the old ones
  forget() {
    this.pages = [null, null];
    this.lines = null;
    for (const n of ["uBare", "uFull", "uBareDark", "uFullDark", "uSeen", "uNone"]) this.u[n].value = this.empty;
  }
}
