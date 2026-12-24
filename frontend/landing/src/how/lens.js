// The photo of the shop's camera behind its lens. One rectangle with a shader, drawn over the picture by the page's own renderer (stage.over), and before it a veil that lets the picture
// run out softly where words stand (never a css mask: that stops Chrome). The telephone on the kitchen table shows the same photo through the same sums (PHOTO), so nothing jumps where one becomes the other.
import { CustomBlending, SrcAlphaFactor, ZeroFactor, Vector2, Vector3, Vector4 } from "three";
import { flat } from "../three/stage.js";
import { U } from "../three/light.js";

const val = (value) => ({ value });
// uDay, uDark: the photo by day and by night (screen colours, first row at the bottom, see-through where the plain page is). uv: 0..1 from the upper left corner; a: width / height
export const PHOTO = /* glsl */ `
uniform sampler2D uDay, uDark; uniform float uNight; uniform vec3 uPage;
vec3 seenBy(sampler2D t, vec2 at) { vec4 c = texture(t, vec2(at.x, 1.0 - at.y)); return c.rgb + uPage * (1.0 - c.a); }
vec3 photoAt(vec2 uv, float a, float bend, float light) {
  vec2 c = (uv - 0.5) * vec2(a, 1.0); float r2 = dot(c, c) * 4.0 / (a * a + 1.0), r = sqrt(r2); // 1 in the corner
  vec2 at = 0.5 + (uv - 0.5) * (1.0 + bend * r2) / (1.0 + bend); // the edge is pressed together: straight things bend
  vec3 col = pow(mix(seenBy(uDay, at), seenBy(uDark, at), uNight), vec3(2.2));
  col *= vec3(0.830, 0.860, 0.862) * (1.0 - 0.16 * r2) * mix(1.0, 0.20, smoothstep(0.62, 1.10, r)) * light; // tinted glass, and dark towards the corners
  return pow(col, vec3(1.0 / 2.2));
}
`;
const HEAD = "precision highp float; in vec2 vUv; out vec4 color; uniform vec2 uSize; uniform float uDpr;\n";
const FRAG =
  HEAD +
  PHOTO +
  /* glsl */ `
uniform vec4 uBox; uniform vec3 uDisc; uniform float uBend, uLight, uRound, uSolid, uRim;
void main() {
  vec2 p = vec2(vUv.x, 1.0 - vUv.y) * uSize, uv = (p - uBox.xy) / uBox.zw; float a = uBox.z / uBox.w; vec2 c = (uv - 0.5) * vec2(a, 1.0);
  float rr = uRound * 0.5; vec2 d = abs(c) - vec2(a, 1.0) * 0.5 + rr; float e = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - rr, f = mix(1.0 / (uBox.w * uDpr), 0.15, uRound), m = 1.0 - smoothstep(-f, 0.0, e); // soft and round in the glass, straight and sharp on the page
  float g = distance(p, uDisc.xy) - uDisc.z; m *= 1.0 - smoothstep(-1.0 / uDpr, 0.0, mix(g, e * uBox.w, uRim)); // its outline is the glass's own, until the glass becomes the picture
  if (m <= 0.0) { color = vec4(0.0); return; }
  color = vec4(photoAt(uv, a, uBend, uLight) * m, m * uSolid);
}`;
// how much of the picture below stays: runs out at the upper edge and along the column of words
export const VEIL = "uniform vec4 uEdges; uniform float uStay; float stays(vec2 p) { return uStay * smoothstep(0.0, 1.0, (p.y - uEdges.x) / uEdges.y) * smoothstep(0.0, 1.0, (p.x - uEdges.z) / uEdges.w); }\n";
export const MULTIPLY = { blending: CustomBlending, blendSrc: ZeroFactor, blendDst: SrcAlphaFactor };
export const NO_EDGE = [-1e4, 1, -1e4, 1];

export class Lens {
  constructor(stage) {
    this.stage = stage;
    this.size = val(new Vector2(1, 1));
    this.dpr = val(1);
    this.day = val(null);
    this.dark = val(null);
    const shared = { uSize: this.size, uDpr: this.dpr, uNight: U.uNight, uPage: U.uPage };
    this.u = { uBox: val(new Vector4(0, 0, 1, 1)), uDisc: val(new Vector3(0, 0, 1)), uBend: val(0), uLight: val(1), uRound: val(0), uSolid: val(1), uRim: val(1) };
    this.glass = flat(FRAG, { ...shared, uDay: this.day, uDark: this.dark, ...this.u }, { premultipliedAlpha: true });
    this.stay = val(1);
    this.edges = val(new Vector4(...NO_EDGE));
    this.veil = flat(HEAD + VEIL + "void main() { color = vec4(stays(vec2(vUv.x, 1.0 - vUv.y) * uSize)); }", { ...shared, uStay: this.stay, uEdges: this.edges }, MULTIPLY);
    this.photos = [null, null];
    this.shown = null;
  }
  // The photo by day (0) or by night (1): a render target. While only one of them is there it stands for both
  set(photo, night) {
    this.photos[night] = photo;
    const [a, b] = this.photos;
    this.day.value = (a ?? b)?.texture ?? null;
    this.dark.value = (b ?? a)?.texture ?? null;
  }
  forget() {
    this.photos = [null, null];
    this.day.value = this.dark.value = null;
  }
  // s: what inGlass() of the rail says, or null: no glass. veil: { stay, top, soft, left } or null. The last fifth of the way into the glass moves nothing but these numbers (the view stands still by then),
  // so a change here has to ask for a new picture itself: without that the flight stood still for 0.2 s and ended in two jumps
  aim(s, veil) {
    const key = JSON.stringify([s, veil], (_, x) => (typeof x === "number" ? Math.round(x * 2000) / 2000 : x));
    if (key !== this.key) this.stage.draw = true;
    this.key = key;
    this.shown = s;
    this.over = veil;
    if (veil) {
      this.stay.value = veil.stay ?? 1;
      const { top, soft, left } = veil;
      this.edges.value.set(top ?? NO_EDGE[0], top === null || top === undefined ? 1 : soft, left ?? NO_EDGE[2], left === null || left === undefined ? 1 : 40);
    }
    if (!s) return;
    const u = this.u;
    u.uBox.value.set(s.x, s.y, s.w, s.h);
    u.uDisc.value.set(s.dome[0], s.dome[1], s.R + 2);
    for (const [k, v] of [["uBend", s.bend], ["uLight", s.light], ["uRound", s.round], ["uSolid", s.solid], ["uRim", s.edge]]) u[k].value = v;
  }
  draw(gl) {
    const { stage } = this;
    if (!this.shown && !this.over) return;
    this.size.value.set(stage.w, stage.h);
    this.dpr.value = stage.ratio;
    const auto = gl.autoClear;
    gl.autoClear = false;
    if (this.over) gl.render(this.veil.s, stage.eye);
    if (this.shown && this.day.value) gl.render(this.glass.s, stage.eye);
    gl.autoClear = auto;
  }
}
