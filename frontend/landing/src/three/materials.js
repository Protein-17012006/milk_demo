// The surfaces. Goods, fixed things, wire and counter are four programs; what a surface is made of is numbers and pictures. All of them read the same light: the cache (cache.js) for everything soft,
// one shadow picture for the sun, the room (light.js) for what shines.
import * as THREE from "three";
import { HEAD, CURVE, WINDOW, PANE, SCREEN, PERSON, ROOM, CACHE, SHADOW, GLOSS, STILL, POSTS } from "./glsl.js";
import { U } from "./light.js";
import { SIZE } from "./pack.js";
import { READING_GLSL } from "../scan/light-line.js";
import { MATERIALS } from "../data.gen.js";

// What the current step of quality allows (quality.js): SHADOWS taps of the shadow (0: none), BUMPS, GROUND: the sun on the counter is seen in what shines, CHROME: the wires mirror the goods (NEAR, set for them alone)
export const how = { SHADOWS: 10, NEAR: 0, BUMPS: 1, GROUND: 1, CHROME: 1 };
const defines = (more = {}) => {
  const d = { ...more };
  for (const k of Object.keys(how)) if (how[k]) d[k] = how[k];
  return d;
};
export const posts = {
  uPosts: { value: 0 },
  uLoose: { value: 0 },
  uPost: { value: Array.from({ length: POSTS }, () => new THREE.Vector4()) },
  uPostB: { value: Array.from({ length: POSTS }, () => new THREE.Vector4()) },
  uInk: { value: Array.from({ length: POSTS }, () => new THREE.Vector4()) },
};

const VERT =
  HEAD +
  /* glsl */ `
in vec4 position, normal; in vec2 uv, uv2; in vec4 aMat;
#ifdef MANY
in vec4 aP, aQ;
#endif
#ifdef SIDES
in vec3 aL, aR; out vec3 vLeft, vRight; flat out vec4 vQ; flat out float vLies; // what stands left and right of this package throws this colour; 1: it lies (in the basket), 0: it stands
#endif
uniform mat4 projectionMatrix, viewMatrix, modelMatrix; uniform float uSize, uUnit;
out vec3 vP, vN, vL, vM; out vec2 vUv, vUv2; flat out float vMat, vUnit;
void main() {
  vec3 l = position.xyz * uSize, n = normal.xyz; vL = l; vM = n; vUv = uv; vUv2 = uv2; vMat = aMat.x; vUnit = uUnit;
#ifdef MANY
  vUnit = aP.w - 1.0; l = aP.xyz + l + 2.0 * cross(aQ.xyz, cross(aQ.xyz, l) + aQ.w * l); n += 2.0 * cross(aQ.xyz, cross(aQ.xyz, n) + aQ.w * n);
#endif
  vec4 w = modelMatrix * vec4(l, 1.0); vP = w.xyz; vN = mat3(modelMatrix) * n; gl_Position = projectionMatrix * viewMatrix * w;
#ifdef MANY
#ifdef SIDES
  vLeft = aL; vRight = aR; vQ = aQ; vLies = 1.0 - abs(1.0 - 2.0 * (aQ.x * aQ.x + aQ.z * aQ.z));
#endif
  if (aP.w < 0.5) gl_Position = vec4(3.0, 3.0, 3.0, 1.0);
#endif
}`;

const FRAG =
  HEAD +
  CURVE +
  WINDOW +
  SCREEN +
  ROOM +
  CACHE +
  SHADOW +
  GLOSS +
  READING_GLSL +
  /* glsl */ `
in vec3 vP, vN, vL, vM; in vec2 vUv, vUv2; flat in float vMat, vUnit; out vec4 color; uniform vec3 cameraPosition;
uniform int uPosts; uniform vec4 uPost[${POSTS}], uPostB[${POSTS}], uInk[${POSTS}]; uniform vec4 uStripAt; uniform float uTube; uniform int uLook; uniform vec4 uGoods; uniform float uSunOn, uDim, uMoves; // uMoves: 1 while something moves
const vec3 STEEL = vec3(0.597, 0.651, 0.638);

// under the lamp of the night a mirror sees whatever lies towards the visitor brighter than the eye does (shop-light.js: goods.mirror), or the steel bottoms in the basket would be black holes
float visitor(vec3 r) { return mix(1.0, uGoods.y, ramp(uGoods.z, uGoods.w, r.z)); }
// what lies below the horizon in a mirror: the board of the shelf, or the counter with the sun on it
vec3 under(vec3 p, vec3 r, float k) {
  r.y = min(r.y, -0.06); vec3 q = p - r * (max(p.y, 0.0) / r.y); vec2 e = (vec2(uBoard.x, uBoard.z) - abs(vec2(q.x, q.z - uBoard.y))) / (0.03 + k * 1.5 * length(q - p)); float on = p.y > -0.02 ? ramp(-0.5, 0.5, min(e.x, e.y)) : 0.0;
  vec3 board = on > 0.0 ? STEEL * 0.94 * onBoard(q.xz) : vec3(0.0), c = p + r * ((uCounter - p.y) / r.y), light = uLevel + poolOn(c.xz) * uPoolLight;
#ifdef GROUND
  light += uSunLight * -uSunWay.y * sunThrough(c);
#endif
  return mix(uPaint * light * visitor(r), board, on);
}
#ifdef NEAR
// the neighbours in a mirror: what the strongest of them shows there, and how much of the room is left
vec4 beside(vec3 p, vec3 r, float k, float self) {
  float h = max(length(r.xz), 1e-3), e = r.y / h, best = 0.02, clear = 1.0, w = 2.2 * k; vec2 d = r.xz / h; int who = -1; float far = 0.0;
  for (int i = 0; i < uPosts; i++) {
    vec4 b = uPostB[i]; if (abs(b.w - self) < 0.5 || b.z < 0.01 || b.w > 24.5) continue; vec4 a = uPost[i]; vec2 v = a.xy - p.xz; float along = dot(v, d), size = a.z + a.w; if (along < -size || dot(v, v) > 45.0) continue; float t, c;
    if (a.w == 0.0) { if (along <= 0.0) continue; float s = abs(v.x * d.y - v.y * d.x); c = 0.5 + (a.z - s) / (w * along); if (c <= 0.0) continue; t = along - sqrt(max(a.z * a.z - s * s, 0.0)); }
    else { vec2 inv = 1.0 / (d + vec2(d.x < 0.0 ? -1e-4 : 1e-4, d.y < 0.0 ? -1e-4 : 1e-4)), m = v * inv, q = abs(inv) * a.zw; float t0 = max(m.x - q.x, m.y - q.y), t1 = min(m.x + q.x, m.y + q.y); if (t1 <= 0.0 || t0 < 0.0) continue; t = t0; c = 0.5 + 0.5 * (t1 - t0) / (w * max(t, 0.02)); if (c <= 0.0) continue; }
    t = max(t, 0.02); c = min(c, 1.0) * b.z * ramp(-k, k, (b.y - p.y) / t - e) * ramp(-k, k, e - (b.x - p.y) / t); clear *= 1.0 - c; if (c > best) { best = c; who = i; far = t; }
  }
  if (who < 0) return vec4(0.0, 0.0, 0.0, clear);
  vec4 b = uPostB[who]; float y = clamp((p.y + far * e - b.x) / (b.y - b.x), 0.02, 0.98); vec3 g; if (b.w > 23.5) g = onBox(vec3(0.0, y * uBoxSize.y, 0.0), vec3(-d.x, 0.0, -d.y)); else { float a = atan(-d.x, -d.y) - uInk[who].w; g = cell(corner(b.w) + vec2(1.0 + fract(a / (2.0 * PI) + 0.5) * 32.0, rung(y))); }
  g += uSunLight * max(dot(vec3(d.x, 0.0, d.y), uSunWay), 0.0) * 0.55; return vec4(uInk[who].rgb * g * (1.0 - clear), clear);
}
#endif
// the lamp over the shelf, as a bright line in what shines. foot: how much the mirror turns within one pixel; a line narrower than that is spread over it with the same energy
float tube(vec3 p, vec3 r, float rough, float foot) { vec2 o = uStripAt.yz - p.yz; float l = length(r.yz), t = dot(o, r.yz) / max(l * l, 1e-4); if (t <= 0.0) return 0.0; float s = abs(o.x * r.z - o.y * r.y) / max(l, 1e-3), w = 0.11 + length(o) * (0.004 + rough * rough * 0.9 + foot), x = abs(p.x + r.x * t - uStripAt.x); return 46.0 * 0.11 / w * exp(-s * s / (w * w)) * ramp(uStripAt.w + w * 2.0, uStripAt.w - w * 2.0, x); }

vec3 bent(vec3 r, vec3 n, float rough) { float a = rough * rough; return normalize(mix(n, r, (1.0 - a) * (sqrt(1.0 - a) + a))); } // a rough skin does not mirror along r, but nearer to its own normal
vec3 seen(vec3 p, vec3 r, float rough, float self, float foot) { // what a mirror of this roughness shows; foot: as in tube()
  float k = 0.06 + 1.1 * rough * rough, low = ramp(k, -k, r.y); vec3 c = mix(mirror(r, rough) * visitor(r), under(p, r, k), low);
#ifndef AWAY
  if (uTube > 0.0) c += uTube * tube(p, r, rough, foot) * (1.0 - low); // (not in the glass of the shop's camera, which hangs as high as the lamp: there it stood as two white shards at the rim)
#endif
#ifdef NEAR
  vec4 b = beside(p, r, k, self); c = c * b.a + b.rgb;
#endif
  return c;
}
vec3 seen(vec3 p, vec3 r, float rough, float self) { return seen(p, r, rough, self, 0.0); }
// how much of the sun gets here: through the window, past the other things
// There is one shadow picture. While a car passes it is turned to the car (uByCar; shop.js, Lights), and the weak light of the street goes without for that second and a half. One look into it for both: a second one would cost every program time to translate.
// uByCar: 0 to 1 the picture is the sun's or the street lamp's, from 1 to 2 the car's; near 1, where it is turned, its shade is faint (in the closing the street is four times as bright: there its shade went and came in one picture)
uniform float uByCar; float carHere = 1.0;
float sunAt(vec3 p, vec3 g, float k) {
  float s = k > 0.0 && dot(g, uSunWay) < 0.05 ? uSunOn * sunThrough(p) : 0.0; if (s <= 0.002 && uByCar < 1.0) return 0.0;
  float b = mix(1.0, behind(p, g, 1.0, gl_FragCoord.xy), abs(uByCar - 1.0)); if (uByCar >= 1.0) { carHere = b; return s; } return s * b;
}
// One surface: ink, how rough, metal or not, how open the place lies, the soft light e that arrives there, c what it mirrors, k and sun from sunAt
vec3 lit(vec3 p, vec3 n, vec3 v, vec3 ink, float rough, float metal, float f0, float open, vec3 e, vec3 c, float k, float sun) {
  float nv = clamp(dot(n, v), 0.0, 1.0); vec3 F0 = mix(vec3(f0), ink, metal), way = -uSunWay; vec2 ab = skin(rough, nv);
  vec3 f = F0 * ab.x + ab.y, h = normalize(v + way), F = F0 + (1.0 - F0) * pow(1.0 - max(dot(v, h), 0.0), 5.0);
  // what arrives: the soft light, the sun (through window and shutter: sunAt), a passing car, the telephone's screen
  vec3 come = e * open + uSunLight * k * sun + uCarLight * max(-dot(n, uCarWay), 0.0) * (uCarLight.x > 0.0 ? carThrough(p) * carHere : 0.0) + screenOn(p, n);
  vec3 shine = f * c * mix(open, 1.0, 0.25) + F * uSunLight * PI * sun * glint(n, v, way, rough);
  if (uLook == 1) return come; if (uLook == 2) return shine; if (uLook == 3) return (n * 0.5 + 0.5) * (n * 0.5 + 0.5) * 4.0; if (uLook == 4) return ink;
  return ink * (1.0 - metal) * (1.0 - f0 * ab.x - ab.y) * come + shine; // lacquered steel is part metal, part paint: the paint's share only loses what a paint throws back
}
// a neighbour that takes light away also stands in the mirror: the part of the room that is left there, in its colours
vec3 shut(vec3 e, vec3 n) { return min(e / max(atOpen(n), 1e-4), vec3(1.0)); }
void put(vec3 c, float a) { if (uLook > 0) { color = vec4(sqrt(clamp(c / 4.0, 0.0, 1.0)), 1.0) * step(0.5, a); return; } color = vec4((toScreen(neutralIn(c, uDim)) + grain(gl_FragCoord.xy) / 255.0) * a, a); }
`;

// where the soft light of a fixed part comes from: the board, the panel behind, the rail in front have cells of their own; everything else takes what an open place gets
const FIXED = /* glsl */ `
uniform vec2 uTickets[6]; // the paper tickets on the rail: where, and how much each one brightens when its product is pointed at
// the paper stands a little before the rail: a thin dark edge right of it and below it
float besideTicket(vec3 p) { float s = 0.0; for (int i = 0; i < 6; i++) { vec2 d = vec2(p.x - uTickets[i].x - 0.31, -0.325 - p.y); if (d.x > -0.62 && d.x < 0.2 && d.y > -0.32 && d.y < 0.1) s = max(s, exp(-length(max(d, vec2(0.0))) / 0.03)); } return 1.0 - 0.5 * s; }
vec3 roomFor(vec3 p, vec3 n) {
  vec3 a = n * n, open = atOpen(n); if (abs(p.x) > uBoard.x + 0.3 || p.z > uBoard.y + uBoard.z + 0.25 || p.z < uBoard.y - uBoard.z - 0.25 || p.y > uBoard.w + 0.5) return open;
  if (n.x > 0.7 && p.x < 0.2 - uBoard.x && p.y > 0.0) return onBoard(vec2(0.15 - uBoard.x, p.z)) * mix(0.45, 0.8, uNight); /* the inner face of the left bracket lives on what the board beside it gives */
  float in_ = ramp(uBoard.z + 0.01, uBoard.z - 0.06, abs(p.z - uBoard.y)) * ramp(uBoard.x + 0.01, uBoard.x - 0.05, abs(p.x)) * step(-0.03, p.y), up = ramp(0.0, 1.0, p.y / uBoard.w); vec3 b = onBoard(p.xz), flat_ = atOpen(vec3(0.0, 1.0, 0.0)), near = mix(b / flat_, vec3(1.0), up);
  vec3 level = n.y > 0.0 ? mix(flat_, mix(b, flat_, up), in_) : open, face = n.z > 0.0 ? (p.z < uBoard.y - uBoard.z + 0.12 ? onPanel(p.xy) : p.z > uBoard.y + uBoard.z - 0.12 ? onRail(p.xy) : open * mix(vec3(1.0), near, in_)) : open * mix(vec3(1.0), near, in_), side = open * mix(vec3(1.0), near, in_); return (level * a.y + face * a.z + side * a.x) / (a.x + a.y + a.z);
}`;
const numberOf = (name) => MATERIALS.findIndex((m) => m.name === name); // numbers can change with every import, names do not
const table = `const vec4 TINT[${MATERIALS.length}] = vec4[](${MATERIALS.map((m) => `vec4(${m.color.map((v) => v.toFixed(4))})`)}); const vec4 MADE[${MATERIALS.length}] = vec4[](${MATERIALS.map((m) => `vec4(${m.rough.toFixed(3)}, ${m.metal.toFixed(1)}, ${m.special.toFixed(1)}, 0.04)`)});`;

const material = ({ uniforms, fragment, many = false, size = SIZE, more = {}, ...o }) =>
  new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3,
    defines: defines(many ? { MANY: 1, ...more } : more),
    uniforms: { ...U, ...posts, uSize: { value: size }, uUnit: { value: -9 }, ...uniforms },
    vertexShader: VERT,
    fragmentShader: FRAG + fragment,
    ...o,
  });

// ---- the goods
// kind: 0 can, 1 carton, 2 tin. label: the print; ink: colours of the other parts of a can (foot, rim, seal). Metal and roughness come from orm
export const goodsMaterial = ({ label, ink, orm, bump, wrapUV, kind = 0 }) =>
  material({
    many: true,
    more: { SIDES: 1 },
    uniforms: {
      uLabel: { value: label },
      uInkMap: { value: ink },
      uOrm: { value: orm },
      uBump: { value: bump },
      uWrapUV: { value: new THREE.Vector4(...wrapUV) },
      uKind: { value: kind },
      uTab: { value: 9 }, // where round a can the tab of its seal is (goods.js sets it for every shape)
    },
    fragment: /* glsl */ `
in vec3 vLeft, vRight; flat in float vLies; flat in vec4 vQ; uniform float uTab; uniform sampler2D uLabel, uInkMap, uOrm, uBump; uniform vec4 uWrapUV; uniform float uKind;
float groove(float x) { float i = floor(x), f = fract(x); return mix(fract(sin(i * 91.17) * 437.58), fract(sin((i + 1.0) * 91.17) * 437.58), f * f * (3.0 - 2.0 * f)); }
void main() {
  bool wrap = vMat < 0.5; vec2 q = wrap ? uWrapUV.xy + uWrapUV.zw * vUv : vUv, dx = dFdx(q), dy = dFdy(q); vec3 g = normalize(vN), n = g, orm = textureGrad(uOrm, q, dx, dy).rgb, ink = wrap ? textureGrad(uLabel, vUv, dFdx(vUv), dFdy(vUv)).rgb : textureGrad(uInkMap, q, dx, dy).rgb;
#ifdef BUMPS
  vec3 b = textureGrad(uBump, q, dx, dy).xyz * 2.0 - 1.0; n = bumped(vP, g, q, vec3(b.x, -b.y, b.z));
#endif
  // the tab of the seal lies on the print of the can, its end a little away from the paper: a thin shade round it, a little to the right and down. In millimetres
  if (wrap && uKind < 0.5 && vL.y > 2.1 && dot(vL.xz, vL.xz) < 0.1358) {
    float a = atan(vL.x, vL.z) - uTab; a -= 6.2831853 * floor(a / 6.2831853 + 0.5);
    vec2 q = vec2(abs(a * 36.6 - 0.4) / 12.2, max(223.0 - vL.y * 100.0, 0.0) / 8.9);
    ink *= 1.0 - 0.45 * exp(-max(pow(pow(q.x, 1.8) + pow(q.y, 1.8), 0.5556) - 1.0, 0.0) * 6.0);
  }
  vec3 e; float top = ramp(0.3, 0.8, vM.y), low = ramp(-0.3, -0.8, vM.y); if (uKind > 0.5) { e = boxSide(vUnit, uKind, vL, vM); if (top > 0.0) e = mix(e, boxLid(vUnit, uKind, vL), top); if (low > 0.0) e = mix(e, footOf(vUnit, sizeOf(uKind).xz, vL), low); } else { vec3 side = vM.x * vL.x + vM.z * vL.z < 0.0 ? vec3(vM.x, vL.y, vM.z) : vL; e = canSide(vUnit, side); if (top > 0.0 && vL.y > (wrap ? 2.0 : 1.0)) e = mix(e, canLid(vUnit, vL), top); if (low > 0.0) e = mix(e, footOf(vUnit, vec2(0.36), vL), low); }
  // the inner wall of the lid's rim looks the other way than the can does at that place (above). Bumps turn the soft light, too:
#ifdef BUMPS
  e *= clamp(atOpen(n) / max(atOpen(g), 1e-3), vec3(0.4), vec3(1.7));
#endif
  // turn: how far a bare metal rim turns within one pixel. While something moves the rolled rims of can and tin mirror as softly as that, or they are a row of dots (at rest the shifted pictures do it)
  float turn = length(fwidth(g)), soft = uMoves * orm.b * turn, rough = clamp(orm.g + 0.35 * turn + 0.5 * soft, 0.05, 1.0), k = max(-dot(n, uSunWay), 0.0); vec3 v = normalize(cameraPosition - vP), r = reflect(-v, n), left = mix(shut(e, g), vec3(1.0), max(top, orm.b * ramp(0.15, -0.25, r.y))); vec4 q2 = vec4(0.0); q2.w = ramp(0.25, 0.85, abs(r.x)) * (1.0 - top); q2.rgb = r.x > 0.0 ? vRight : vLeft; if (vLies > 0.5) { float g_ = dot(q2.rgb, vec3(0.2126, 0.7152, 0.0722)); q2.rgb = max(g_ + (q2.rgb - g_) * 2.0, 0.0); } /* in the basket the neighbour is close: its own full colour, and the sun on its side that looks at the window */ q2.rgb *= e + uSunLight * (0.12 + (vLies > 0.5 && r.x > 0.0 && uSunOn > 0.0 ? 0.45 * sunThrough(vP) : 0.0));
  r = mix(r, bent(r, n, rough), top);
  // the rolled steel ring under the lid is three pixels high: the lamp is spread over what one of them turns, or it falls between them and the ring is a black line
  bool ring = uKind < 0.5 && orm.b > 0.5 && vL.y > 2.2 && vL.y < 2.27;
  vec3 c = seen(vP, r, rough, vUnit, ring ? 1.2 * turn : soft); if (ring) c *= 1.0 + 0.35 * uTube;
  // The steel of a can's bottom is turned: its fine grooves run round, so every point mirrors a fan of the room, from the middle outwards. That gives it soft light and dark sectors;
  // without them it is a china plate. Only the room and the plain counter are in the fan: whatever is called several times here is translated several times before the shelf can appear
  float x = length(vL.xz) * 70.0, far = fwidth(x), steel = uKind < 0.5 ? low * orm.b : 0.0;
  if (steel > 0.0) {
    vec3 out_ = vec3(vL.x, 0.0, vL.z) * 70.0 / max(x, 0.07), f = vec3(0.0); float s = 0.0;
    out_ += 2.0 * cross(vQ.xyz, cross(vQ.xyz, out_) + vQ.w * out_);
    for (int i = 0; i < 6; i++) {
      float t = (float(i) - 2.5) * 0.36, w = exp(-t * t); vec3 d = reflect(-v, normalize(n + out_ * t));
      f += w * mix(mirror(d, 0.2), uPaint * uLevel, ramp(0.1, -0.1, d.y)) * visitor(d); s += w;
    }
    float fine = 0.2 * ramp(1.2, 0.4, far) * groove(x) + 0.1 * ramp(1.2, 0.4, far * 2.6) * groove(x * 2.6);
    vec3 fan = f / s; float lum = dot(fan, vec3(0.2126, 0.7152, 0.0722)), mean = dot(uPaint * uLevel, vec3(0.2126, 0.7152, 0.0722));
    // A pale disc before a white counter reads as glass. What tells steel is its form: the rolled rim that catches the light, the dark fold inside it, the sunk panel that is darker than the counter, and harder light and dark in the fan
    fan *= mix(0.42, 1.12, ramp(0.45, 1.15, lum / max(mean, 1e-3)));
    float fold = ramp(20.2, 21.4, x) * ramp(23.4, 22.2, x), rim = ramp(22.6, 23.8, x) * ramp(26.6, 25.4, x), step_ = ramp(13.6, 14.4, x) * ramp(15.8, 15.0, x);
    c = mix(c, fan, 0.85 * steel) * (1.0 - steel * (0.06 + fine + 0.62 * fold + 0.22 * step_)) * (1.0 + steel * 0.55 * rim);
    // by night there is hardly anything in that fan, and the bottom had the colour of the counter: the can looked cut off. What the lit shelf throws on the counter comes back to it, most of it to the rolled edge
    c += steel * uTube * vec3(0.86, 0.95, 1.0) * (0.17 * (1.0 - fine) + 0.35 * ramp(22.0, 24.5, x) * ramp(27.5, 25.5, x));
  }
  // The bottom of a tin is gold, and under the lamp of the night it had only the blue counter to mirror: gold times blue is a grey-green board. The lamp is white, so what comes back of it is gold;
  // it lies across the plate as one soft streak that wanders when the tin turns
  float plate = uKind > 1.5 ? low * orm.b * uTube : 0.0;
  if (plate > 0.0) { float s = dot(vL.xz, vec2(0.86, -0.5)) + 0.3 * r.x; c = mix(c, vec3(1.0, 0.9, 0.74) * (dot(c, vec3(0.2126, 0.7152, 0.0722)) * 0.62 + 0.62 * exp(-s * s * 34.0)), plate); }
  if (uKind < 0.5) q2.w *= ramp(0.04, 0.1, vL.y); // the bottom looks away from the neighbour: no red ring in it
  c = mix(c * left, q2.rgb * 0.9, q2.w * clamp(1.15 - left.g + 0.7 * vLies * ramp(0.35, -0.1, r.y), 0.0, 1.0));
  if (uKind > 1.5) c = mix(c, ink * e, orm.b * step(0.7, vL.y) * ramp(0.22, -0.12, r.y)); // the lid of the tin lies in a rim: what looks flat across it meets that rim, not the dim end of the room
  vec3 o = lit(vP, n, v, ink, rough, orm.b, 0.04, orm.r, e, c, k, sunAt(vP, g, k)); if (uRead.y > 0.0) o = readingLight(o, vP, n, v, ink, 1.0 - rough); put(o, 1.0);
}`,
  });

// ---- the clear cap of a can: what it mirrors is added whole, what it holds back grows towards its edges
export const capMaterial = () =>
  material({
    many: true,
    uniforms: {},
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    fragment: /* glsl */ `
void main() { // the far wall is seen through the near one, that draws the thin grey rim at the back
  vec3 g = normalize(vN) * (gl_FrontFacing ? 1.0 : -1.0), v = normalize(cameraPosition - vP); float nv = max(dot(g, v), 0.0), side = pow(1.0 - nv, 2.6), veil = 0.085 + 0.42 * side, rough = min(0.10 + 0.35 * length(fwidth(g)), 1.0), k = max(-dot(g, uSunWay), 0.0), sun = sunAt(vP, g, k);
  float f = min((0.04 + 0.96 * pow(1.0 - nv, 5.0)) * 1.7, 1.0), a = 1.0 - (1.0 - veil) * (1.0 - f) * (0.885 - 0.20 * side); vec3 c = seen(vP, reflect(-v, g), rough, vUnit), body = vec3(0.90, 0.915, 0.915) * (atOpen(g) + uSunLight * sun * k), shine = uSunLight * PI * sun * glint(g, v, -uSunWay, rough) * 0.07;
  put((body * veil * (1.0 - f) + c * f + shine) / a, a);
}`,
  });

// ---- shelf, pushers, cardboard box, camera, lamp, telephone, the counter as furniture
export const thingMaterial = ({ map = null, ao = null, bump = null, unit = -9, clear = false, many = false, show = null, size, away = false } = {}) =>
  material({
    many,
    size,
    more: away ? { AWAY: "true" } : {},
    uniforms: { uMap: { value: map }, uAo: { value: ao }, uBump: { value: bump }, uUnit: { value: unit }, uGlow: thingMaterial.glow, uShow: show || { value: 1 } },
    ...(clear || show ? { transparent: true, premultipliedAlpha: true, depthWrite: !clear, side: clear ? THREE.DoubleSide : THREE.FrontSide } : {}),
    fragment:
      FIXED +
      table +
      /* glsl */ `
uniform sampler2D uMap, uAo, uBump; uniform vec4 uGlow; uniform float uShow; // light on the camera, tube, picture of the telephone; how far a set piece has come into view
#ifndef AWAY
#define AWAY false
#endif
uniform vec4 uGivenAt, uGivenAim; uniform vec3 uGivenLight; uniform vec2 uGivenSize;
// the wide soft light on the visitor's side that belongs to the lamp of the night also reaches the shop's camera and the body of the lamp. They hang close to it: fifteen points of it, not three as in cache.js
// The shop's camera. It is white, and one looks at it from near: the soft light of a direction is the mean of seven looks (one alone shows the cells of the cache as upright stripes), and by day the white wall
// gives light back to its dark side. By night the cooler at the right edge shines past it from behind (COOLER: its middle): a thin line along its right side, or it would have the colour of the page
const vec3 COOLER = vec3(5.9, 2.5, -8.6), COLD = vec3(0.82, 0.93, 1.0);
bool isCamera(int m) { return m >= ${numberOf("SET_cam_white")} && m <= ${numberOf("SET_cam_lens")}; }
vec3 softRoom(vec3 n) {
  vec3 a = normalize(cross(n, vec3(0.31, 0.93, 0.19))), b = cross(n, a), s = atRoom(n);
  for (int i = 0; i < 6; i++) { float t = float(i) * 1.0472; s += atRoom(normalize(n + 0.3 * (cos(t) * a + sin(t) * b))); }
  s /= 7.0; return s + (1.0 - uNight) * 0.2 * max(vec3(0.0), 1.0 - s) + uNight * 1.2 * uLevel; // by night: a white thing before a wall is lighter than the wall
}
vec3 given(vec3 p, vec3 n) { float s = 0.0; for (int i = 0; i < 15; i++) { vec3 o = uGivenAt.xyz + vec3(1.0, 0.0, 0.0) * (float(i % 5) - 2.0) * uGivenSize.x * 0.2 + vec3(0.0, -uGivenAim.z, uGivenAim.y) * (float(i / 5) - 1.0) * uGivenSize.y / 3.0 - p; float r2 = dot(o, o); s += max(dot(n, o), 0.0) * max(-dot(o, uGivenAim.xyz), 0.0) / (r2 * r2); } return uGivenLight * s / 15.0; }
void body() {
  int m = int(vMat + 0.5); vec4 t = TINT[m], k_ = MADE[m]; vec3 g = normalize(vN) * (gl_FrontFacing ? 1.0 : -1.0), n = g, ink = t.rgb; float rough = k_.x, open = 1.0, alpha = 1.0, s = k_.z; vec2 dx = dFdx(vUv), dy = dFdy(vUv);
  if (s > 1.5 && s < 3.5) ink = textureGrad(uMap, vUv, dx, dy).rgb;
  else if (s > 10.5 && s < 11.5) { open = textureLod(uAo, vUv2, 0.0).r; open /= 1.0 - 0.6 * (1.0 - open); /* what hides light here is pale steel: it gives a good part of it back */ if (m == ${numberOf("SET_plastic")}) open = max(open, 0.8); }
  else if (s > 0.5 && s < 1.5) { vec2 q = vUv * 128.0 - 8.0, c = fract(q) - 0.5; float w = max(length(vec2(length(dx), length(dy))) * 128.0 * 0.7, 1e-3); alpha = mix(clamp((length(c) - 0.225) / w + 0.5, 0.0, 1.0), 0.841, ramp(0.35, 0.8, w)); }
#ifdef BUMPS
  if (s > 2.5 && s < 3.5) { vec3 b = textureGrad(uBump, vUv, dx, dy).xyz * 2.0 - 1.0; n = bumped(vP, g, vUv, vec3(b.xy * vec2(0.366, -0.366), b.z)); }
#endif
  if (s > 4.5 && s < 5.5) { put(vec3(1.0, 0.144, 0.007) * (uGlow.x + 0.4 * uNight), 1.0); return; } if (s > 5.5 && s < 6.5 && uGlow.y > 0.0) { put(mix(t.rgb * atOpen(n), vec3(3.6, 3.9, 4.0), uGlow.y), 1.0); return; }
  if (!AWAY && s > 10.5 && g.z > 0.8 && vP.z > uBoard.y + uBoard.z - 0.1) open *= besideTicket(vP); bool box = abs(vUnit - 24.0) < 0.5, clear = s > 7.5 && s < 10.5, edge = s > 8.5 && s < 9.5; vec3 e = box ? onBox(vL, vM) : AWAY ? (isCamera(m) ? softRoom(g) : atRoom(g)) + (uTube > 0.0 && vP.y > 2.0 ? given(vP, g) : vec3(0.0)) : roomFor(vP, g), v = normalize(cameraPosition - vP); rough = min(rough + 0.35 * length(fwidth(g)), 1.0);
  if (m == ${numberOf("SET_counter_paint")}) e *= mix(0.72, 1.0, ramp(uCounter - 0.2, uCounter - 0.72, vP.y)); // the body of the counter stands in the shade of its plate
  float k = edge ? abs(dot(n, uSunWay)) : max(-dot(n, uSunWay), 0.0), sun = sunAt(vP, edge ? -uSunWay : g, k); vec3 c = seen(vP, bent(reflect(-v, n), n, rough), rough, vUnit);
  if (s > 7.5 && s < 8.5 && !AWAY && vP.y > 0.0) c *= min(onBoard(vP.xz) / max(atOpen(vec3(0.0, 1.0, 0.0)), 1e-3), vec3(1.0)); // a divider mirrors what stands beside it, not the open room
  if (AWAY && clear) c *= mix(0.25, 1.0, ramp(-0.1, 0.3, reflect(-v, n).y)); // the dome of the shop's camera is black glass: below it this mirror knows only the pale counter, and that made it milky
  if (AWAY && uNight > 0.0 && (isCamera(m) || clear)) {
    vec3 l = normalize(COOLER - vP); e += uNight * 0.3 * COLD * max(dot(g, l), 0.0); c += uNight * 1.8 * COLD * ramp(0.72, 0.96, dot(reflect(-v, n), l)) * (clear ? (gl_FrontFacing ? ramp(0.02, 0.4, dot(n, v)) : 0.0) : 1.0); // (in the glass a soft streak on its near side, not at its very edge: there it stood as a string of beads)
  }
  if (clear) { // clear plastic: it mirrors at its skin and lets the rest through; its cut edge gathers light
    float f = (0.04 + 0.96 * pow(1.0 - max(dot(n, v), 0.0), 5.0)) * 0.9, a = edge ? 0.46 : s < 8.5 ? 0.0 : 0.84; vec3 body = edge ? 0.4 * vec3(0.80, 0.88, 0.865) * (e + atOpen(-g) + uSunLight * sun * k) : s < 8.5 ? vec3(0.0) : t.rgb * e;
    /* The far skin of a sheet: seen from inside at a flat angle it throws nearly everything back, so from the side a clear divider looks a little dark */
    if (s < 8.5 && !gl_FrontFacing) { a = 0.6 * ramp(0.80, 0.66, dot(n, v)); body = 0.25 * a * c; } a = 1.0 - (1.0 - a) * (1.0 - f); vec3 o = (body * (1.0 - f) + c * f) / a; if (edge && uRead.y > 0.0) o = readingLight(o, vP, n, v, vec3(0.5), 0.9); put(o, a); return; }
  vec3 o = lit(vP, n, v, ink, rough, k_.y, t.a < 1.5 && (m == ${numberOf("SET_carton")} || m == ${numberOf("SET_carton_n")}) ? 0.024 : 0.04, open, e, c, k, sun); if (s > 1.5 && s < 2.5) for (int i = 0; i < 6; i++) o += ink * 0.8 * uTickets[i].y * step(abs(vP.x - uTickets[i].x), 0.4); if (!AWAY && uRead.y > 0.0) o = readingLight(o, vP, n, v, ink, 1.0 - rough); put(o, alpha);
}
void main() { body(); color *= uShow; }`,
  });
thingMaterial.glow = { value: new THREE.Vector4(1.6, 0, 0, 0) };

// ---- the wire basket: chrome is nothing but what it mirrors, so the shelf beside it is added here
export const wireMaterial = () =>
  material({
    more: how.CHROME ? { NEAR: 1 } : {},
    uniforms: {},
    fragment: /* glsl */ `
bool grip; vec3 ink, v; float rough, foot, sun; uniform int uLooks;
// what a wire shows towards us where it looks to g, on the screen
vec3 wire(vec3 g) {
  vec3 r = reflect(-v, g), c = seen(vP, r, rough, -9.0); float k = max(-dot(g, uSunWay), 0.0);
  if (uTube > 0.0) c += uTube * tube(vP, r, rough, foot * 1.2);
  float zf = uBoard.y + uBoard.z + 0.04, t = (zf - vP.z) / min(r.z, -1e-3); vec3 h = vP + r * t; float b = 0.03 + rough * rough * t;
  if (r.z < 0.0 && t > 0.0) c = mix(c, STEEL * onRail(h.xy), ramp(-0.56 - b, -0.56 + b, h.y) * ramp(0.02 + b, 0.02 - b, h.y) * ramp(uBoard.x + b, uBoard.x - b, abs(h.x)));
  vec3 o = lit(vP, g, v, ink, sqrt(max(rough * rough, foot * 0.3)), grip ? 0.0 : 1.0, 0.04, 1.0, atOpen(g), c * mix(1.0, 0.86, ramp(uCounter + 0.75, uCounter, vP.y)), k, k > 0.0 ? sun : 0.0);
  return uLook > 0 ? sqrt(clamp(o / 4.0, 0.0, 1.0)) : toScreen(neutralIn(o, uDim));
}
void main() {
  vec3 g = normalize(vN), dx = dFdx(g), dy = dFdy(g), axis = cross(g, dot(dx, dx) > dot(dy, dy) ? dx : dy), front = g, side = g;
  grip = abs(vMat - ${numberOf("SET_grip")}.0) < 0.5; v = normalize(cameraPosition - vP); foot = length(abs(dx) + abs(dy));
  ink = grip ? vec3(0.0194, 0.0262, 0.0331) : vec3(0.62, 0.63, 0.635); rough = grip ? 0.46 : min(0.085 + 0.35 * foot, 0.75);
  // A wire is four to nine pixels wide, and the lines it mirrors are narrower than one of them. One look a pixel turns them into a rope, until the shifted pictures at rest have been averaged. So each
  // pixel looks uLooks times, side by side across the wire, and shows the mean, as they do: while something moves there is one picture only. A wire is round: where a point lies across it (u, from -1 to 1) says where it looks to
  int looks = grip || dot(axis, axis) < 1e-9 ? 1 : uLooks; float lo = 0.0, hi = 0.0;
  if (looks > 1) {
    axis = normalize(axis); front = normalize(v - axis * dot(v, axis)); side = cross(axis, front);
    float u = dot(g, side), wide = 0.5 * length(vec2(dot(dx, side), dot(dy, side))); lo = clamp(u - wide, -0.99, 0.99); hi = clamp(u + wide, -0.99, 0.99);
  }
  sun = sunAt(vP, looks > 1 ? -uSunWay : g, 1.0); vec3 s = vec3(0.0);
  // (the number of looks is a uniform on purpose: a number the compiler knows makes it write the whole wire down that many times, and all of it is translated before the shelf can appear)
  for (int i = 0; i < looks; i++) { float u = mix(lo, hi, (float(i) + 0.5) / float(looks)); s += wire(looks > 1 ? front * sqrt(1.0 - u * u) + side * u : g); }
  color = vec4(s / float(looks) + (uLook > 0 ? 0.0 : grain(gl_FragCoord.xy) / 255.0), 1.0);
}`,
  });

// ---- the counter. Where nothing happens it is the page itself: nothing is drawn. room: the furniture in the places "side" and "people"; wall: the wall and the floor behind it
const WALL_GLSL =
  PANE.replace(/uniform vec3 uSunWay;|uniform vec3 uCarWay;/g, "")
    .replace("uCounter,", "")
    .replace(/float (sun|car)Through/g, "float $1Whole") + PERSON;
export const pageMaterial = ({ wall = 0, show } = {}) =>
  material({
    size: 1,
    more: wall ? { WALL: 1 } : {},
    uniforms: { uKind: { value: wall }, uShow: show || { value: 1 } },
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
    fragment:
      STILL +
      (wall ? WALL_GLSL : "") +
      /* glsl */ `
#define SKIRT 0.76
uniform sampler2D uQuiet, uQuietWas; uniform float uQuietK; uniform vec4 uDyn, uView, uPart, uTop; uniform float uKind, uShow, uEdge, uSkirting; uniform vec3 uWallPaint;
void main() {
  vec3 p = vP, way = -uSunWay, n = uKind > 1.5 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0), paint = uKind > 1.5 ? uWallPaint : uPaint, room = vec3(1.0);
  vec4 dyn = vec4(1.0); float pool = 1.0; // dyn: what goods in the basket and in the air leave of the light, with what they give back (rgb); how open it is (a)
  if (uKind < 0.5) {
    vec2 m = (p.xz - uDyn.xy) / uDyn.zw, s = shadeOn(p.xz); if (all(greaterThan(m, vec2(0.0))) && all(lessThan(m, vec2(1.0)))) dyn = textureLod(uCache, (vec2(0.0, 88.0) + clamp(m * vec2(192.0, 48.0), vec2(0.5), vec2(191.5, 47.5))) / CELLS, 0.0); room = s.x * dyn.rgb; pool = s.y * mix(dyn.a, 1.0, 0.25 * dyn.a);
  }
#ifdef WALL
  float sun = uSunLight.x > 0.0 ? sunWhole(p) : 0.0;
#else
  float sun = uSunLight.x > 0.0 ? sunThrough(p) : 0.0;
#endif
  float car = uCarLight.x > 0.0 ? carThrough(p) : 0.0;
  if ((uByCar >= 1.0 ? car : sun) > 0.002) { float b = mix(1.0, behind(p, n, 1.0, gl_FragCoord.xy), abs(uByCar - 1.0)); if (uByCar >= 1.0) car *= b; else sun *= b; }
  vec3 light = uLevel * room, come = sun * uSunLight * max(dot(n, way), 0.0) + car * uCarLight * max(-dot(n, uCarWay), 0.0);
  if (uKind < 1.5) light += come;
  vec3 along = vec3(0.0); // the weak light of the lamp round the foot of the shelf. It is laid over the rest at the end, because it may come nearer to the words: "Cover a product" stands right under the leg
  if (uKind < 0.5) {
    if (uTube > 0.0) { vec2 by = byLamp(p.xz); by.y *= mix(1.0, pool, step(uFineAt.y, p.z) * ramp(uFineAt.x, uFineAt.x + 1.0, p.x) * ramp(uFineAt.x + uFineAt.z, uFineAt.x + uFineAt.z - 1.4, p.x)); float foot = mix(1.0, footing(p.xz), uTube); light = (light + vec3(0.95, 0.985, 1.0) * uTube * by.x * dyn.a + poolOn(p.xz) * uPoolLight * pool) * foot; along = by.y * foot * uPoolLight; }
    light += screenOn(p, n) * dyn.a;
  }
  vec3 seen_ = uPaint * light + (uKind > 1.5 ? paint * come : vec3(0.0));
#ifdef WALL
  if (uKind > 1.5) seen_ *= personShade(p.xy);
#endif
  vec3 T = likePage(toScreen(neutral(seen_))), d = (T - uPage) * 255.0; const vec3 W = vec3(0.2126, 0.7152, 0.0722);
  float r = dot(T, W) / dot(uPage, W), big = max(abs(d.r), max(abs(d.g), abs(d.b))), x = ramp(0.6, 1.0, uNight), k = ramp(0.9, 5.0, big);
  // behind the words it is plain: faint wide shade (and at night the lamp's light) runs out slowly before them, the sun keeps its edge
  vec2 at = uPart.z > 0.0 ? uPart.xy + gl_FragCoord.xy * uPart.zw : gl_FragCoord.xy / uView.xy; vec2 near = mix(texture(uQuietWas, at).rg, texture(uQuiet, at).rg, uQuietK) * 255.0; float words = mix(near.r, near.g, uNight), wide = uView.w, deep = clamp((0.97 - r) / 0.09, 0.0, 1.0);
  float slow = ramp(8.0, 64.0 + 110.0 * k * wide, words), fast = ramp(8.0, 64.0, words), q = r < 1.0 ? mix(slow, fast, deep) : ramp(8.0, 64.0 + 120.0 * x * k * wide, words);
  d *= k * q;
#ifndef WALL
  if (along.g > 0.0) d += (likePage(toScreen(neutral(uPaint * (light + along)))) - T) * 255.0 * fast;
#else
  if (uKind > 1.5) { float h = p.y - uCounter + 9.0 - SKIRT; d += uSkirting * mix(13.0, 11.0, uNight) * ramp(-0.10, -0.02, h) * exp(-max(h, 0.0) / mix(0.2, 0.1, uNight)) * ramp(8.0, 64.0, words); } // the skirting along the wall catches the light: measured in the Blender pictures
#endif
  big = max(abs(d.r), max(abs(d.g), abs(d.b))); if (big < 0.4 && uKind < 0.5 && uEdge < 0.5) { color = vec4(0.0); return; }
  vec3 c = uPage + d / 255.0 + grain(gl_FragCoord.xy) * clamp((big - 0.4) / 1.5, 0.0, 1.0) * 0.9 / 255.0; float a = uShow;
  if (uKind < 0.5 && uEdge > 0.0) { vec2 i = min(p.xz - uTop.xy, uTop.zw - p.xz) / max(fwidth(p.xz), 1e-4); a *= mix(1.0, clamp(min(i.x, i.y) + 0.5, 0.0, 1.0), uEdge); } // seen from further away the page is the top of a counter: it ends at the edge
  color = vec4(clamp(c, 0.0, 1.0), 1.0) * a;
}`,
  });

// A picture on a sheet that shows screen colours as they are: the cooler at the edge of the place "side". Left half by day, right half by night
export const sheetMaterial = (map, show) =>
  new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3,
    uniforms: { uMap: { value: map }, uNight: U.uNight, uShow: show },
    transparent: true,
    premultipliedAlpha: true,
    depthWrite: false,
    vertexShader:
      "in vec3 position; in vec2 uv; uniform mat4 projectionMatrix, modelViewMatrix; out vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader:
      "precision highp float; uniform sampler2D uMap; uniform float uNight, uShow; in vec2 vUv; out vec4 color; void main() { vec4 a = texture(uMap, vec2(vUv.x * 0.5, 1.0 - vUv.y)), b = texture(uMap, vec2(vUv.x * 0.5 + 0.5, 1.0 - vUv.y)); color = mix(vec4(a.rgb * a.a, a.a), vec4(b.rgb * b.a * 0.62, b.a), uNight) * uShow; }", // by night not all of its light: beside the dark page it took the eye away from the shop's camera
  });
