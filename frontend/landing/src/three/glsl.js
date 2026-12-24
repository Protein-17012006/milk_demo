// Pieces of shader text that several surfaces share. All light is counted "over PI": colour on the screen = toScreen(neutral(paint * light)).
import { SUN_GLSL, COUNTER_GLSL } from "../shop-light.js";
import { MIRROR } from "../data.gen.js";

export const POSTS = 28; // things that stand in each other's light: up to 24 packages, the cardboard box, the panel behind, spare
// The atlas of the light cache, in cells: 24 packages (6 x 4, each 42 x 12: 34 round its side, 8 for its lid and above that its underside), then the board, the panel behind, the rail in front, the box, the counter, and what an open place gets by direction
export const ATLAS = { w: 256, h: 136 };

export const HEAD = /* glsl */ `precision highp float; precision highp int; precision highp sampler2D; precision highp sampler2DShadow;
#define PI 3.14159265
float ramp(float a, float b, float x) { x = clamp((x - a) / (b - a), 0.0, 1.0); return x * x * (3.0 - 2.0 * x); }
`;

export const CURVE = /* glsl */ `
// The curve that keeps the colours of printed packages (Khronos PBR Neutral, the same as in the Blender pictures). It takes from every colour most of its darkest part. d: how bright the room is, 1 with sun
// or lamp: then it is that curve exactly. In the dark (0.2) white and grey would lose nearly everything and red and yellow nothing: white print darker than the ink round it. So there the foot of the curve is as much smaller
vec3 neutralIn(vec3 c, float d) {
  float x = min(c.r, min(c.g, c.b)) / d; c -= d * (x < 0.08 ? x - 6.25 * x * x : 0.04);
  float p = max(c.r, max(c.g, c.b)); if (p < 0.76) return c;
  float n = 1.0 - 0.0576 / (p + 0.24 - 0.76); return mix(c * n / p, vec3(n), 1.0 - 1.0 / (0.15 * (p - n) + 1.0));
}
vec3 neutral(vec3 c) { return neutralIn(c, 1.0); }
vec3 toScreen(vec3 c) { c = clamp(c, 0.0, 1.0); return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
float grain(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))) - 0.5; }
`;

// The window with its bars, the plant and the shutter as shop-light.js sums it up is long to translate and long to count. It only changes with the light, so light.js draws it once into a small
// picture (red: for the sun or the street lamp, green: for a passing car), and every surface just looks up the place where its light came through the wall.
// The full sums: for that picture, and for the second pane on the back wall. shop-light.js has the size of the slats as numbers; here they are a uniform, because the closing's shutter has finer ones.
const swap = (text, pairs) => pairs.reduce((t, [from, to]) => { if (!t.includes(from)) throw new Error("shop-light.js has changed: " + from); return t.replaceAll(from, to); }, text);
export const PANE = swap(SUN_GLSL, [
  ["uniform float uShutter, uSlats,", "uniform vec2 uSlat; uniform float uShutter, uSlats,"],
  ["abs(fract(d / 0.800 + 0.5) - 0.5) * 0.800", "abs(fract(d / uSlat.x + 0.5) - 0.5) * uSlat.x"], ["uSlats * 0.200 * 0.5", "uSlats * uSlat.y * 0.5"], ["step(0.800 * 0.5, d)", "step(uSlat.x * 0.5, d)"],
  // the pane on the wall has come as far as the light on the counter: its edge is as soft as the one there, and it fades towards one side. With a sharp edge one room had two kinds of sun
  ["textureLod(uPane, wv, 1.0).r", "textureLod(uPane, wv, 3.4).r * mix(0.8, 1.0, clamp(wv.x, 0.0, 1.0))"],
]);
export const WINDOW = COUNTER_GLSL + /* glsl */ `
uniform sampler2D uSun; uniform vec4 uSunU, uSunV, uCarU, uCarV; uniform vec3 uSunWay, uCarWay; uniform vec2 uSoft; uniform float uCounter; // uSoft: how soft the edge is per unit of the way from the window
float sunThrough(vec3 p) { vec4 q = vec4(p, 1.0); return textureLod(uSun, vec2(dot(uSunU, q), dot(uSunV, q)), log2(max(1.0, (p.x + 16.0) * uSoft.x))).r; }
float carThrough(vec3 p) { vec4 q = vec4(p, 1.0); return textureLod(uSun, vec2(dot(uCarU, q), dot(uCarV, q)), log2(max(1.0, (p.x + 16.0) * uSoft.y))).g; }
`;

// The telephone's screen as a lamp: a lit rectangle, its corners as one sees them from its lit side, lower left first. Exact for a face that sees all of it (Lambert, one line per edge);
// what lies behind the screen gets nothing. The light is counted as everywhere: add it to the light that arrives, before the paint. Without a screen (uScreenLight 0) nothing is counted.
export const SCREEN = /* glsl */ `
uniform vec3 uScreen[4], uScreenLight;
vec3 screenOn(vec3 p, vec3 n) {
  if (uScreenLight.g <= 0.0) return vec3(0.0);
  float s = 0.0;
  for (int i = 0; i < 4; i++) {
    vec3 a = normalize(uScreen[i] - p), b = normalize(uScreen[(i + 1) & 3] - p), c = cross(a, b);
    s += acos(clamp(dot(a, b), -1.0, 1.0)) * dot(n, c) / max(length(c), 1e-6);
  }
  return uScreenLight * max(0.0, -s * 0.1591549);
}
`;
// The shade of somebody who stands before the wall (People in the picture): a small picture of what is left of the light, red by day, green by night, 1 / 1.02 = all of it. As in person/person.js, SHADE.
export const PERSON = /* glsl */ `
uniform sampler2D uPerson; uniform vec4 uPersonAt;
float personShade(vec2 p) {
  if (uPersonAt.z <= 0.0) return 1.0;
  vec2 u = clamp((p - uPersonAt.xy) / uPersonAt.zw, 0.0, 1.0), n = vec2(textureSize(uPerson, 0)); vec4 s = texture(uPerson, (u * (n - 1.0) + 0.5) / n) * 1.02;
  return mix(s.r, s.g, uNight);
}
`;

// The room as a mirror of some roughness sees it (combined for the moment by light.js).
export const ROOM = /* glsl */ `
uniform sampler2D uMirror;
float step_(float r) { return r < ${MIRROR.rough[1]} ? (r - ${MIRROR.rough[0]}) / ${(MIRROR.rough[1] - MIRROR.rough[0]).toFixed(4)} : r < 0.2 ? 1.0 + (r - ${MIRROR.rough[1]}) / ${(0.2 - MIRROR.rough[1]).toFixed(4)} : r < 0.3 ? 2.0 + (r - 0.2) * 10.0 : r < 0.45 ? 3.0 + (r - 0.3) / 0.15 : 4.0 + (r - 0.45) * 4.0; }
vec3 mirror(vec3 r, float rough) {
  float l = clamp(step_(rough), 0.0, 5.0), a = min(floor(l), 4.0), y = clamp((0.5 - asin(clamp(r.y, -1.0, 1.0)) / PI) * 64.0, 0.5, 63.5), x = atan(r.z, r.x) / (2.0 * PI) + 0.5;
  return mix(textureLod(uMirror, vec2(x, (a * 64.0 + y) / 384.0), 0.0).rgb, textureLod(uMirror, vec2(x, ((a + 1.0) * 64.0 + y) / 384.0), 0.0).rgb, l - a);
}
`;

// The shade of the fixed things on the counter, baked in Blender: 1 where nothing stands in the light. x: of the room at this moment, y: of the lamp's pool
export const STILL = /* glsl */ `
// uBack: what the things lit by the lamp give back to the counter (red with a full shelf, green with an empty one); what shelf and goods leave of the lamp itself (blue)
uniform sampler2D uStill, uStillEmpty, uFine, uBack; uniform vec4 uStillAt, uFineAt, uAlong; uniform vec3 uFall; uniform float uFull;
vec3 baked(sampler2D t, vec2 q) { return all(greaterThanEqual(q, vec2(0.0))) && all(lessThanEqual(q, vec2(1.0))) ? textureLod(t, q, 0.0).rgb * 1.1 : vec3(1.0); }
vec2 shadeOn(vec2 p) {
  vec2 q = (p - uStillAt.xy) / uStillAt.zw; vec3 s = mix(baked(uStillEmpty, q), baked(uStill, q), uFull), w = baked(uFine, (p - uFineAt.xy) / uFineAt.zw); float late = clamp(uNight * 1.25 - 0.12, 0.0, 1.0);
  return vec2(mix(mix(s.r, s.g, 0.59) * w.r, s.b * w.g, late), p.y < uFineAt.y ? 0.0 : min(w.b, 1.0));
}
// x: what they give back. y: the lamp over the shelf also lights the counter that carries it: a weak light all round its foot, as wide as uAlong says (how strong, how far it reaches, how far under the shelf it begins),
// with the shade of board, sides and feet. Without it the bright legs ended on nothing by night
// footing: the small dark line where the four feet touch the counter; they are 0.38 deep and 0.07 wide. The shade picture is too coarse for it
float footing(vec2 p) { vec2 d = max(abs(abs(vec2(p.x, p.y - uBoard.y)) - vec2(uBoard.x - 0.035, uBoard.z - 0.26)) - vec2(0.035, 0.19), 0.0); return 1.0 - uAlong.w * exp(-dot(d, d) * 110.0); }
vec2 byLamp(vec2 p) { vec2 q = (p - uStillAt.xy) / uStillAt.zw; if (any(lessThan(q, vec2(0.0))) || any(greaterThan(q, vec2(1.0)))) return vec2(0.0); vec3 g = textureLod(uBack, q, 0.0).rgb; vec2 d = max(abs(vec2(p.x, p.y - uBoard.y)) - uBoard.xz + uAlong.z, 0.0); return vec2(mix(g.y, g.x, uFull) * 0.275, uAlong.x * ramp(uAlong.y, 0.0, length(d)) * ramp(1.0, 0.0, dot(uFall, vec3(p, 1.0))) * min(g.b * 1.1, 1.0)); }
`;

// Reading the light cache. unit: number of the package, l and n: place and direction in its own space.
export const CACHE = /* glsl */ `
uniform sampler2D uCache; uniform vec4 uBoard; uniform vec4 uBoxAt, uBoxSize; // board: half its width, its middle (z), half its depth, height of the panel behind. box: its foot; half its width, height, half its depth
const vec2 CELLS = vec2(${ATLAS.w}.0, ${ATLAS.h}.0);
vec2 corner(float unit) { return vec2(mod(unit, 6.0) * 42.0, floor(unit / 6.0) * 12.0); }
float rung(float h) { return clamp(acos(1.0 - 2.0 * clamp(h, 0.0, 1.0)) / PI * 12.0, 0.5, 11.5); } // rows lie closer at the foot and at the top
vec3 cell(vec2 at) { return textureLod(uCache, at / CELLS, 0.0).rgb; }
vec3 canSide(float unit, vec3 l) { return cell(corner(unit) + vec2(1.0 + (atan(l.x, l.z) / (2.0 * PI) + 0.5) * 32.0, rung(l.y / 2.3))); }
vec3 canLid(float unit, vec3 l) { return cell(corner(unit) + vec2(38.0, 4.0) + clamp(l.xz / 0.389, -1.0, 1.0) * 3.0); }
vec3 sizeOf(float kind) { return kind > 1.5 ? vec3(0.4885, 0.784, 0.2725) : vec3(0.25, 1.24, 0.1925); } // half the width, the height, half the depth. kind: 0 can, 1 carton, 2 tin
vec3 sideCell(float unit, float f, float k, float y) { return cell(corner(unit) + vec2(f * 8.0 + 4.0 + clamp(k, -1.0, 1.0) * 3.0, y)); }
vec3 boxSide(float unit, float kind, vec3 l, vec3 n) { // a carton has four sides; the corners of a tin are round, there two sides count
  vec3 s = sizeOf(kind); float y = rung(l.y / s.y), a = kind > 1.5 ? n.z * n.z / max(n.x * n.x + n.z * n.z, 1e-4) : step(abs(n.x), abs(n.z)); vec3 e = vec3(0.0);
  if (a > 0.0) e += a * sideCell(unit, n.z > 0.0 ? 0.0 : 2.0, l.x / s.x * sign(n.z), y); if (a < 1.0) e += (1.0 - a) * sideCell(unit, n.x > 0.0 ? 1.0 : 3.0, -l.z / s.z * sign(n.x), y); return e;
}
vec3 footOf(float unit, vec2 half_, vec3 l) { return cell(corner(unit) + vec2(38.0, 10.0) + clamp(l.xz / half_, -1.0, 1.0) * vec2(3.0, 1.0)); } // the underside: seen as soon as something lies in the basket
vec3 boxLid(float unit, float kind, vec3 l) { return cell(corner(unit) + vec2(38.0, 4.0) + clamp(l.xz / sizeOf(kind).xz, -1.0, 1.0) * 3.0); }
vec3 onBoard(vec2 q) { return cell(vec2(0.0, 48.0) + clamp((vec2(q.x / uBoard.x, (q.y - uBoard.y) / uBoard.z) * 0.5 + 0.5) * vec2(192.0, 40.0), vec2(0.5), vec2(191.5, 39.5))); }
vec3 onPanel(vec2 q) { return cell(vec2(192.0, 62.0) + clamp(vec2(q.x / uBoard.x * 0.5 + 0.5, q.y / uBoard.w) * vec2(64.0, 10.0), vec2(0.5), vec2(63.5, 9.5))); }
vec3 onRail(vec2 q) { return cell(vec2(192.0, 72.0) + clamp(vec2(q.x / uBoard.x * 0.5 + 0.5, (q.y + 0.6) / 0.6) * vec2(64.0, 4.0), vec2(0.5), vec2(63.5, 3.5))); }
vec3 onBox(vec3 l, vec3 n) { vec3 a = abs(n); float f = 4.0; vec2 k = vec2(l.x / uBoxSize.x, l.z / uBoxSize.z) * 0.5 + 0.5; if (a.y > a.x && a.y > a.z) return cell(vec2(233.0, 49.0) + k * vec2(8.0, 12.0)); bool front = a.z > a.x; f = front ? (n.z > 0.0 ? 0.0 : 2.0) : (n.x > 0.0 ? 1.0 : 3.0); k = vec2((front ? l.x / uBoxSize.x * sign(n.z) : -l.z / uBoxSize.z * sign(n.x)) * 0.5 + 0.5, l.y / uBoxSize.y); return cell(vec2(192.0 + f * 10.0, 48.0) + vec2(1.0, 0.5) + clamp(k, 0.0, 1.0) * vec2(8.0, 13.0)); }
vec3 openAt(vec3 n, float x) { vec3 a = n / (abs(n.x) + abs(n.y) + abs(n.z)); vec2 q = a.y < 0.0 ? (1.0 - abs(a.zx)) * vec2(a.x < 0.0 ? -1.0 : 1.0, a.z < 0.0 ? -1.0 : 1.0) : a.xz; return cell(vec2(x, 104.0) + q * 15.0); }
vec3 atOpen(vec3 n) { return openAt(n, 208.0); } // what an open place gets from this direction
vec3 atRoom(vec3 n) { return openAt(n, 240.0); } // the same without the lamp over the shelf
vec3 onCounter(vec2 q) { return cell(vec2(0.0, 88.0) + clamp((q - vec2(-6.0, -1.5)) / vec2(12.0, 7.5) * vec2(192.0, 48.0), vec2(0.5), vec2(191.5, 47.5))); }
`;

// The shadow of the sun (at night: of the street lamp): one picture of distances, seen along its light. The edge is as soft as the sun's disc makes it.
export const SHADOW = /* glsl */ `
#ifdef SHADOWS
uniform sampler2DShadow uShadow; uniform sampler2D uDepth; uniform mat4 uShadowAt; uniform vec4 uShadowPx; uniform float uTurn; // uShadowPx: one unit in the picture (x, y), its depth in units, spare
float behind(vec3 p, vec3 n, float wide, vec2 px) {
  vec4 q = uShadowAt * vec4(p + n * (0.006 + 0.012 * sqrt(max(0.0, 1.0 - dot(n, uSunWay) * dot(n, uSunWay)))), 1.0); vec3 s = q.xyz; if (any(lessThan(s.xy, vec2(0.002))) || any(greaterThan(s.xy, vec2(0.998)))) return 1.0; s.z = min(s.z, 1.0) - 0.0004;
#if SHADOWS > 4
  float a = (grain(px) + 0.5 + uTurn) * 6.2832, near = 0.0, m = 0.0; vec2 look = uShadowPx.xy * 0.034 * wide;
  for (int i = 0; i < 5; i++) { float b = a + float(i) * 2.39996, r = sqrt((float(i) + 0.5) / 5.0), d = textureLod(uDepth, s.xy + vec2(cos(b), sin(b)) * r * look, 0.0).r; if (d < s.z - 0.0015) { near += d; m += 1.0; } }
  float gap = m > 0.0 ? (s.z - near / m) * uShadowPx.z : 0.0; vec2 soft = max(uShadowPx.xy * 0.0052 * gap * wide, vec2(1.2, 1.2) / vec2(textureSize(uDepth, 0))); float sum = 0.0;
  for (int i = 0; i < SHADOWS; i++) { float b = a + float(i) * 2.39996, r = sqrt((float(i) + 0.5) / float(SHADOWS)); sum += textureLod(uShadow, vec3(s.xy + vec2(cos(b), sin(b)) * r * soft, s.z), 0.0); }
  return sum / float(SHADOWS);
#elif SHADOWS == 1
  return textureLod(uShadow, s, 0.0); // for light that comes back from somewhere, one look is enough
#else
  vec2 soft = uShadowPx.xy * 0.006 * wide; return 0.25 * (textureLod(uShadow, vec3(s.xy + soft * vec2(0.9, 0.35), s.z), 0.0) + textureLod(uShadow, vec3(s.xy + soft * vec2(-0.35, 0.9), s.z), 0.0) + textureLod(uShadow, vec3(s.xy + soft * vec2(-0.9, -0.35), s.z), 0.0) + textureLod(uShadow, vec3(s.xy + soft * vec2(0.35, -0.9), s.z), 0.0));
#endif
}
#else
float behind(vec3 p, vec3 n, float wide, vec2 px) { return 1.0; }
#endif
`;

// How a surface answers the light: the share a glossy skin throws back (with roughness and angle), and the highlight of the sun.
export const GLOSS = /* glsl */ `
vec2 skin(float rough, float nv) { vec4 r = rough * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04); float a = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y; return vec2(-1.04, 1.04) * a + r.zw; }
float glint(vec3 n, vec3 v, vec3 l, float rough) { vec3 h = normalize(v + l); float nh = max(dot(n, h), 0.0), nl = max(dot(n, l), 0.0), nv = max(dot(n, v), 1e-3), a = max(rough * rough, 0.0025), a2 = a * a, d = nh * nh * (a2 - 1.0) + 1.0, g = 0.5 / (nl * sqrt(nv * nv * (1.0 - a2) + a2) + nv * sqrt(nl * nl * (1.0 - a2) + a2) + 1e-5); return nl * g * a2 / (PI * d * d); }
vec3 bumped(vec3 p, vec3 n, vec2 uv, vec3 b) { // a bump picture on any shape, without stored directions
  vec3 q0 = dFdx(p), q1 = dFdy(p); vec2 u0 = dFdx(uv), u1 = dFdy(uv); vec3 a = cross(q1, n), c = cross(n, q0), t = a * u0.x + c * u1.x, s = a * u0.y + c * u1.y; float d = max(dot(t, t), dot(s, s)), k = d == 0.0 ? 0.0 : inversesqrt(d); return normalize(t * (b.x * k) + s * (b.y * k) + n * b.z);
}
`;
