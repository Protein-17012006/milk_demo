// The light cache: how much light of the room, of the lamp and of the neighbours arrives on every package, on the board, the panel, the box and the counter.
// This light changes slowly from place to place and not at all with the eye, so a few thousand cells are enough, and they are only counted again while something moves.
// For every cell we look round in slices. Everything on the shelf stands upright, so in one slice there is a single edge under which the neighbours hide the room: exact, and without
// any noise. Above the edge comes the room (sums over the height, made once: light.js), below it the light that the neighbour itself gives back, from the cache of the picture before.
import * as THREE from "three";
import { HEAD, WINDOW, CURVE, CACHE, SHADOW, POSTS, ATLAS } from "./glsl.js";

// lamp: with the strip lamp of the night. By day a shorter program does (it is translated first; the other one follows in a quiet moment, or at once if the page opens at night).
const FRAG = (shadows, lamp) => HEAD + (shadows ? "#define SHADOWS 1\n" : "") + (lamp ? "#define LAMP\n" : "") + CURVE + WINDOW + "uniform sampler2D uStill; uniform vec4 uStillAt; uniform float uFull;\n" + CACHE + SHADOW + /* glsl */ `
out vec4 color;
#define SUN_BACK 0.2 // how much of the sun's patches comes back onto the things. By nature 1; in the Blender pictures the window sheet swallows most of it (measured there), and those are the measure
uniform int uPosts, uLoose; uniform vec4 uPost[${POSTS}], uPostB[${POSTS}], uInk[${POSTS}]; // (the first uLoose of them lie in the basket or fly)  x, z, half sizes (second 0: round) | bottom, top, how solid, its number | the colour it throws, its turn
uniform vec4 uFoot[24], uQ[24]; uniform int uUnits, uSlices, uSources; // uSlices round (three quarters of them for an upright face); uSources: 3, a number the compiler does not know, so that it keeps the loop a loop                                  // where the packages stand (w: 0 can, 1 carton, 2 tin, -1 not there) and how they are turned
uniform sampler2D uSky;                                                             // sums over the room
uniform vec4 uStripAt, uStripAim, uGivenAt, uGivenAim; uniform vec3 uStripLight, uGivenLight; uniform vec2 uGivenSize; uniform vec4 uDyn; uniform float uSunOn, uEdge; uniform vec3 uUnder; uniform vec4 uTop, uGoods; bool under = false; // uGoods.x: the share of the counter's light that comes up to the things (shop-light.js: goods.back); without it a can has no dark side
// // seen from further away the counter is a piece of furniture: beyond its edge (uTop, as far as uEdge says) lies the dim lower half of the room

float gA(float t) { t = min(t, 1e4); t *= inversesqrt(1.0 + t * t); float q = t * t; return t * (1.27324 - q * (0.21221 + 0.06103 * q * q)); } // share of the room that lies under this height (tangent), for an upright face: (atan(t) + t / (1 + t * t)) * 2 / PI, to 0.002; with atan the program takes 0.15 s longer to translate on Windows. The limit is needed: beside an upright can the height is next to endless, and its square is more than a number can hold
float gB(float t) { t *= t; return t / (1.0 + t); }                      // the same for a level one
vec3 skyA(float az, float g) { return textureLod(uSky, vec2(az / (2.0 * PI) + 0.5, (clamp(g, 0.0, 1.0) * 31.0 + 0.5) / 64.0), 0.0).rgb; }
vec3 skyB(float az, float g) { return textureLod(uSky, vec2(az / (2.0 * PI) + 0.5, (clamp(g, 0.0, 1.0) * 31.0 + 32.5) / 64.0), 0.0).rgb; }
vec3 turned(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }

// Up to three places give light back in one slice: the neighbour above the eye, the neighbour below it, the ground. This finds for one of them where it is (q), where it looks (f), its paint and what the cache knew of it
void source(int m, int who, vec3 p, vec2 d, float t, float high, float floorY, out vec3 q, out vec3 f, out vec3 ink, out vec3 e) {
  vec2 at = p.xz + d * t; f = vec3(-d.x, 0.0, -d.y); vec2 c = vec2(0.5); vec3 add = vec3(0.0); float k = 1.0, off = 0.0; // off: how much of the ground in this direction lies beyond the edge of the counter
  if (m == 2) {
    if (under) off = 1.0; else if (uEdge > 0.0) { vec2 to = (mix(uTop.xy, uTop.zw, step(vec2(0.0), d)) - p.xz) / (d + vec2(d.x < 0.0 ? -1e-4 : 1e-4, d.y < 0.0 ? -1e-4 : 1e-4)); float edge = min(to.x, to.y); off = uEdge * (edge < 0.01 ? 1.0 : gA(max(p.y - uCounter, 0.0) / edge)); }
    f = vec3(0.0, 1.0, 0.0); bool board = floorY > -0.02 && abs(at.x) < uBoard.x && abs(at.y - uBoard.y) < uBoard.z; q = vec3(at.x, board ? 0.0 : uCounter, at.y);
    if (board) { ink = vec3(0.561, 0.612, 0.600); c = vec2(0.0, 48.0) + clamp((vec2(at.x / uBoard.x, (at.y - uBoard.y) / uBoard.z) * 0.5 + 0.5) * vec2(192.0, 40.0), vec2(0.5), vec2(191.5, 39.5)); }
    else { ink = uPaint * uGoods.x; k = 0.0; vec2 g = (at - uDyn.xy) / uDyn.zw; vec4 near = uLoose > 0 && all(greaterThan(g, vec2(0.0))) && all(lessThan(g, vec2(1.0))) ? textureLod(uCache, (vec2(0.0, 88.0) + clamp(g * vec2(192.0, 48.0), vec2(0.5), vec2(191.5, 47.5))) / CELLS, 0.0) : vec4(1.0); vec3 s = mix(vec3(1.0), textureLod(uStill, clamp((at - uStillAt.xy) / uStillAt.zw, 0.0, 1.0), 0.0).rgb * 1.1, uFull); add = uLevel * near.rgb * mix(mix(s.r, s.g, 0.59), s.b, clamp(uNight * 1.25 - 0.12, 0.0, 1.0));
#ifdef LAMP
      add += poolOn(at) * uPoolLight * ramp(1.2, 1.9, at.y) * near.a;
#endif
    }
  } else {
    vec4 b = uPostB[who]; float y = m == 0 ? max(b.x, 0.5 * (p.y + min(b.y, p.y + t * 2.5))) : clamp(p.y - t * 0.6, b.x, b.y), h = clamp((y - b.x) / max(b.y - b.x, 0.01), 0.02, 0.98); q = vec3(at.x, y, at.y); ink = uInk[who].rgb;
    if (b.w < 23.5) { // which side of the package looks at us: also right when it lies in the basket or turns in the air
      int u = int(b.w + 0.5); vec4 back = vec4(-uQ[u].xyz, uQ[u].w); float kind = uFoot[u].w; bool can = kind < 0.5; float lies = can ? clamp(2.0 * dot(uQ[u].xz, uQ[u].xz), 0.0, 1.0) : 0.0, lift = lies * clamp((2.0 * y - b.x - b.y) / max(b.y - b.x, 0.01), -0.95, 0.95); vec3 l = turned(back, f * sqrt(1.0 - lift * lift) + vec3(0.0, lift, 0.0)), on = turned(back, q - uFoot[u].xyz); /* a lying can: low down one sees its dark underside */ float a = fract(atan(l.x, l.z) / (2.0 * PI) + 0.5);
      c = corner(b.w) + (abs(l.y) > 0.7 ? vec2(38.0, l.y > 0.0 ? 4.0 : 10.0) : vec2(can ? 1.0 + a * 32.0 : mod(floor(a * 4.0 + 2.5), 4.0) * 8.0 + 4.0, rung(clamp(on.y / (can ? 2.3 : sizeOf(kind).y), 0.02, 0.98)))); if (abs(l.y) > 0.7) { if (can) ink = l.y > 0.0 ? mix(vec3(0.7), ink, 0.4) : vec3(0.5); else if (kind > 1.5) ink = vec3(0.5, 0.45, 0.33); } // the seal under the clear cap, the metal foot; the gold steel of the tin
    }
    else if (b.w > 24.5) c = vec2(192.0, 62.0) + clamp(vec2(at.x / uBoard.x * 0.5 + 0.5, y / uBoard.w) * vec2(64.0, 10.0), vec2(0.5), vec2(63.5, 9.5)); // the panel behind
    else { bool front = abs(d.y) > abs(d.x); c = vec2(192.0 + (front ? (d.y < 0.0 ? 0.0 : 2.0) : (d.x < 0.0 ? 1.0 : 3.0)) * 10.0 + 5.0, 48.5 + h * 13.0); }
  }
  e = cell(c) * k + add; if (off > 0.0) { e = mix(e * ink, uUnder * (1.0 - 0.145 * d.x + 0.08 * d.y), off); ink = vec3(1.0); f *= 1.0 - off; }
}

// the light that arrives at p on a face that looks along n. self: number of the thing itself (not in its own way); only: 0 all things, 1 none, 2 only what lies in the basket or flies
vec3 lampPart = vec3(0.0);
vec4 gather(vec3 p, vec3 n, float self, int only) {
  float nh = length(n.xz), az = atan(n.z, n.x), up = n.y; bool wall = nh > 0.96; int J = wall ? uSlices * 3 / 4 : uSlices; float span = wall ? PI : 2.0 * PI, w = span / float(J);
  vec3 e = vec3(0.0); float open = 0.0, floorY = p.y > -0.02 && abs(p.x) < uBoard.x + 0.05 && abs(p.z - uBoard.y) < uBoard.z + 0.02 ? 0.0 : uCounter;
#ifdef LAMP
  vec2 all = vec2(1e-6), seen = vec2(1e-6); // the lamp and what the visitor's side gives back of it: all of it, and the part that no neighbour hides
#endif
  int many = only == 1 ? 0 : only == 2 ? uLoose : uPosts; // as a bound, not as a break inside: that would make Windows translate the program at the highest and slowest level
  for (int j = 0; j < J; j++) {
    float f = az + span * ((float(j) + 0.5) / float(J) - 0.5); vec2 d = vec2(cos(f), sin(f)); float k = dot(n.xz, d), GA = 0.0, GB = 0.0, air = 1.0, best = 0.0, low = 0.0, far = 1.0, farLow = 1e3, hang = 0.0, farHang = 1.0; int who = -1, whoLow = -1, whoHang = -1;
    for (int i = 0; i < many; i++) {
      vec4 b = uPostB[i]; if (abs(b.w - self) < 0.5 || b.z < 0.01) continue;
      vec4 a = uPost[i]; vec2 v = a.xy - p.xz; float t, c, t1; // t: how far its near side is, t1: its far side
      if (a.w == 0.0) { float along = dot(v, d), s = abs(v.x * d.y - v.y * d.x); t1 = along + sqrt(max(a.z * a.z - s * s, 0.0)); if (dot(v, v) < a.z * a.z) { t = 0.0; c = 1.0; } else { if (along <= 0.0) continue; c = 0.5 + (a.z - s) / (w * along); if (c <= 0.0) continue; t = along - sqrt(max(a.z * a.z - s * s, 0.0)); } }
      else { vec2 inv = 1.0 / (d + vec2(d.x < 0.0 ? -1e-4 : 1e-4, d.y < 0.0 ? -1e-4 : 1e-4)), m = v * inv, q = abs(inv) * a.zw; float t0 = max(m.x - q.x, m.y - q.y); t1 = min(m.x + q.x, m.y + q.y); if (t1 <= 0.0) continue; t = max(t0, 0.0); c = 0.5 + 0.5 * (t1 - t0) / (w * max(t, 0.02)); if (c <= 0.0) continue; }
      c = min(c, 1.0) * b.z; t = max(t, 0.02); float lo = (b.x - p.y) / (b.x > p.y ? max(t1, t) : t), hi = (b.y - p.y) / t; /* from below one sees its underside: from the far lower edge to the near upper one */
      if (hi > 0.0) { float ga = gA(hi), gb = gB(hi); if (lo < 0.25) { if (c * ga > best) { best = c * ga; who = i; far = t; } GA += c * max(0.0, ga - GA); GB += c * max(0.0, gb - GB); } else { float h = c * clamp(mix(gb - gB(lo), ga - gA(lo), nh), 0.0, 1.0); air *= 1.0 - h; if (h > hang) { hang = h; whoHang = i; farHang = t; } } }
      if (lo < 0.0) { float g = c * (gA(-lo) - gA(max(-hi, 0.0) * t / (t + 0.7))); if (g > low) { low = g; whoLow = i; farLow = t; } }
    }
    open += (1.0 - GB) * air;
    // how much of the slice is room, how much neighbour, how much lies below
    float high = p.y - floorY, wNear, wBelow, wHang; vec3 s;
    if (up >= 0.0) { float h0 = k < 0.0 ? (up > 1e-3 ? -k / up : 1e3) : 0.0, a0 = gA(h0), b0 = gB(h0), ga = max(GA, a0), gb = max(GB, b0), kd = k > 0.0 ? (up > 1e-3 ? k / up : 1e3) : 0.0;
      s = max(k * 0.785398 * skyA(f, ga) + up * 0.5 * skyB(f, gb), 0.0) * air; wNear = max(k * 0.785398 * (ga - a0) + up * 0.5 * (gb - b0), 0.0); wHang = max(k * 0.785398 * (1.0 - ga) + up * 0.5 * (1.0 - gb), 0.0) * (1.0 - air); wBelow = max(k * 0.785398 * gA(kd) - up * 0.5 * gB(kd), 0.0); }
    else { float h1 = k > 0.0 ? k / -up : 0.0, a1 = gA(h1), b1 = gB(h1), ga = min(GA, a1), gb = min(GB, b1), kd = k < 0.0 ? k / up : 0.0;
      s = max(k * 0.785398 * (skyA(f, ga) - skyA(f, a1)) + up * 0.5 * (skyB(f, gb) - skyB(f, b1)), 0.0) * air; wNear = max(k * 0.785398 * ga + up * 0.5 * gb, 0.0); wHang = max(k * 0.785398 * (a1 - ga) + up * 0.5 * (b1 - gb), 0.0) * (1.0 - air); wBelow = k > 0.0 ? k * 0.785398 - up * 0.5 : max(-up * 0.5 * (1.0 - gB(kd)) + k * 0.785398 * (1.0 - gA(kd)), 0.0); }
    if (who < 0) wNear = 0.0; if (whoHang >= 0) { if (wHang > wNear) { who = whoHang; far = farHang; } wNear += wHang; } // what hangs there hides the room, but gives back light of its own
    vec3 weight = vec3(who < 0 ? 0.0 : wNear, wBelow * low, wBelow * (1.0 - low));
    for (int m = 0; m < uSources; m++) {
      float g = m == 0 ? weight.x : m == 1 ? weight.y : weight.z; if (g < 1e-4) continue; vec3 q, look, ink, was; source(m, m == 0 ? who : whoLow, p, d, m == 0 ? far : m == 1 ? farLow : min(high * 1.1 + 0.03, farLow), high, floorY, q, look, ink, was);
      float sun = max(-dot(look, uSunWay), 0.0) * uSunOn; if (sun > 0.0) sun *= sunThrough(q) * behind(q, look, 1.5, vec2(0.0)); s += g * ink * (was + uSunLight * sun * SUN_BACK);
    }
    e += s * w;
#ifdef LAMP
    if (d.y > 0.01) {
      vec2 dz = vec2(uStripAt.z, uGivenAt.z) - p.z, t = dz / d.y, dy = vec2(uStripAt.y, uGivenAt.y) - p.y, dx = d.x * t, r2 = dx * dx + dy * dy + dz * dz, face = max(n.x * dx + n.y * dy + n.z * dz, 0.0), wide = vec2(uStripAt.w, uGivenSize.x * 0.5);
      vec2 q = face * t * t / (r2 * r2) * clamp(0.5 + (wide - abs(p.x + dx - vec2(uStripAt.x, uGivenAt.x))) / (2.0 * w * t), 0.0, 1.0) * step(0.0, dz); q.x *= max(-(dx.x * uStripAim.x + dy.x * uStripAim.y + dz.x * uStripAim.z), 0.0) / max(dz.x, 0.05); q.y *= sqrt(r2.y);
      float g0 = gA(max(dy.y - uGivenSize.y * 0.5, 0.0) / t.y), g1 = gA((dy.y + uGivenSize.y * 0.5) / t.y); all += q; seen += q * air * clamp(vec2(0.5 + (gA(dy.x / t.x) - GA) * 9.0, (g1 - GA) / (g1 - g0)), 0.0, 1.0);
    }
#endif
  }
#ifdef LAMP
  { // the lamp is a bright line: exact for a line, times the part of it one can see from here
    vec2 q = vec2(uStripAt.y - p.y, uStripAt.z - p.z), part = seen / all; float rho = max(length(q), 0.3); q /= rho; float t0 = (uStripAt.x - uStripAt.w - p.x) / rho, t1 = (uStripAt.x + uStripAt.w - p.x) / rho, c = max(-dot(uStripAim.yz, q), 0.0);
    float ahead = dot(n.yz, q); if (abs(n.x) > 1e-3) { float cut = -ahead / n.x; if (n.x > 0.0) { t0 = max(t0, cut); t1 = max(t1, t0); } else { t1 = min(t1, cut); t0 = min(t0, t1); } } /* only the part of the lamp that lies in front of the face */
    float l = ahead * 0.5 * (atan(t1) + t1 / (1.0 + t1 * t1) - atan(t0) - t0 / (1.0 + t0 * t0)) + n.x * 0.5 * (t1 * t1 / (1.0 + t1 * t1) - t0 * t0 / (1.0 + t0 * t0)); vec3 x3 = uGivenAt.x + vec3(-1.0, 0.0, 1.0) * uGivenSize.x / 3.0 - p.x, r2; vec2 o = uGivenAt.yz - p.yz; r2 = x3 * x3 + dot(o, o);
    // the wide soft light from the visitor's side, as three points
    float g = dot(max(n.x * x3 + dot(n.yz, o), 0.0) * max(-(x3 * uGivenAim.x + dot(o, uGivenAim.yz)), 0.0) / (r2 * r2), vec3(1.0 / 3.0)); lampPart = uStripLight * max(l, 0.0) * c / rho * part.x + uGivenLight * g * part.y;
  }
#endif
  return vec4(e / PI, open / float(J));
}

void main() {
  vec2 q = gl_FragCoord.xy; vec3 p = vec3(0.0), n = vec3(0.0, 1.0, 0.0); float self = -9.0; int only = 0; bool shade = false;
  if (q.y < 48.0) { // the packages
    vec2 c = floor(q / vec2(42.0, 12.0)); float id = c.x + 6.0 * c.y; int i = int(id + 0.5); if (c.x > 5.5 || i >= uUnits || uFoot[i].w < -0.5) { color = vec4(0.0); return; } vec2 r = q - c * vec2(42.0, 12.0); vec3 l; float kind = uFoot[i].w; bool can = kind < 0.5; vec3 S = sizeOf(kind); self = id;
    if (r.x > 34.0 && r.y > 8.0) { n = vec3(0.0, -1.0, 0.0); vec2 k = clamp(vec2((r.x - 38.0) / 3.0, r.y - 10.0), vec2(-1.0), vec2(1.0)); l = vec3(k.x * (can ? 0.36 : S.x), -0.005, k.y * (can ? 0.36 : S.z)); if (can && length(l.xz) > 0.36) l.xz *= 0.36 / length(l.xz); }
    else if (r.x > 34.0) { l = can ? vec3((r.x - 38.0) / 3.0 * 0.36, 2.262, (r.y - 4.0) / 3.0 * 0.36) : vec3((r.x - 38.0) / 3.0 * S.x, S.y + 0.005, (r.y - 4.0) / 3.0 * S.z); if (can && length(l.xz) > 0.37) l.xz *= 0.37 / length(l.xz); }
    else { float h = 0.5 - 0.5 * cos(PI * r.y / 12.0); if (can) { float a = ((r.x - 1.0) / 32.0 - 0.5) * 2.0 * PI; n = vec3(sin(a), 0.0, cos(a)); l = n * 0.373 + vec3(0.0, h * 2.3, 0.0); } else { float f = floor(r.x / 8.0), k = clamp((r.x - f * 8.0 - 4.0) / 3.0, -1.0, 1.0); f = min(f, 3.0); float a = f * PI * 0.5; n = vec3(sin(a), 0.0, cos(a)); l = n * (mod(f, 2.0) < 0.5 ? S.z + 0.0015 : S.x + 0.002) + vec3(cos(a), 0.0, -sin(a)) * k * (mod(f, 2.0) < 0.5 ? S.x : S.z) + vec3(0.0, h * S.y, 0.0); } }
    p = uFoot[i].xyz + turned(uQ[i], l); n = turned(uQ[i], n);
  } else if (q.x < 192.0) {
    if (q.y < 88.0) { p = vec3((q.x / 96.0 - 1.0) * uBoard.x, 0.002, uBoard.y + ((q.y - 48.0) / 20.0 - 1.0) * uBoard.z); }                     // the board
    else { p = vec3(uDyn.x + q.x / 192.0 * uDyn.z, uCounter + 0.002, uDyn.y + (q.y - 88.0) / 48.0 * uDyn.w); only = 2; shade = true; } }          // the counter: only what moves on it
  else if (q.y < 62.0) { vec2 r = q - vec2(192.0, 48.0); float f = floor(r.x / 10.0); if (f > 4.5) { color = vec4(0.0); return; } r.x -= f * 10.0; vec2 k = clamp((r - vec2(1.0, f > 3.5 ? 1.0 : 0.5)) / vec2(8.0, f > 3.5 ? 12.0 : 13.0), 0.0, 1.0); self = 24.0;
    if (f > 3.5) p = uBoxAt.xyz + vec3((k.x * 2.0 - 1.0) * uBoxSize.x, uBoxSize.y + 0.01, (k.y * 2.0 - 1.0) * uBoxSize.z); else { float a = f * PI * 0.5; n = vec3(sin(a), 0.0, cos(a)); bool front = mod(f, 2.0) < 0.5; p = uBoxAt.xyz + n * ((front ? uBoxSize.z : uBoxSize.x) + 0.01) + vec3(cos(a), 0.0, -sin(a)) * (k.x * 2.0 - 1.0) * (front ? uBoxSize.x : uBoxSize.z) + vec3(0.0, k.y * uBoxSize.y, 0.0); } }
  else if (q.y < 72.0) { p = vec3(((q.x - 192.0) / 32.0 - 1.0) * uBoard.x, (q.y - 62.0) / 10.0 * uBoard.w, uBoard.y - uBoard.z + 0.05); n = vec3(0.0, 0.0, 1.0); self = 25.0; }   // the panel behind
  else if (q.y < 76.0) { p = vec3(((q.x - 192.0) / 32.0 - 1.0) * uBoard.x, (q.y - 76.0) / 4.0 * 0.6, uBoard.y + uBoard.z + 0.03); n = vec3(0.0, 0.0, 1.0); }          // the rail in front
  else if (q.y >= 88.0 && q.y < 120.0) { vec2 k = (q - vec2(q.x < 224.0 ? 208.0 : 240.0, 104.0)) / 15.0; n = vec3(k.x, 1.0 - abs(k.x) - abs(k.y), k.y); if (n.y < 0.0) n.xz = (1.0 - abs(n.zx)) * vec2(n.x < 0.0 ? -1.0 : 1.0, n.z < 0.0 ? -1.0 : 1.0); n = normalize(n); p = vec3(0.0, 0.8, uBoard.y + uBoard.z + 0.4); only = 1; under = q.x >= 224.0; } // an open place, by direction; and once more for what the lamp over the shelf does not shine on (the counter as furniture, the shop's camera)
  else { color = vec4(0.0); return; }
  vec4 e = gather(p, n, self, only); if (q.x > 192.0 && q.y > 72.0 && q.y < 76.0) { e.rgb *= mix(0.56, 0.8, uNight) + 0.14 * ramp(-3.7, -4.5, p.x) * (1.0 - uNight); } // the rail lies behind the clear channel of the tickets, and the basket stands before it (not before its left end)
  if (only == 1 && q.x > 224.0) lampPart = vec3(0.0); if (q.y < 48.0 && p.y < -0.02) { e.rgb *= 0.86; lampPart *= 0.9; }
  // in the basket the wires take a little of everything (above), on the board the clear dividers do
  if (q.y >= 48.0 && q.y < 88.0 && q.x < 192.0) e.rgb *= 0.93; if (shade) { vec3 open = cell(vec2(240.0, 104.0)); color = vec4(uLoose < 1 ? vec3(1.0) : open.g > 1e-3 ? min(e.rgb / open, vec3(1.6)) : e.aaa, e.a); vec2 in_ = min(p.xz - uDyn.xy, uDyn.xy + uDyn.zw - p.xz); color = mix(vec4(1.0), color, ramp(0.02, 0.62, min(in_.x, in_.y))); /* no edge where this field ends */ } else color = vec4(e.rgb + lampPart, 1.0);
}`;

export class Cache {
  constructor(gl, U, things, { slices = 20, shadows = true } = {}) {
    this.gl = gl; const target = () => new THREE.WebGLRenderTarget(ATLAS.w, ATLAS.h, { type: THREE.HalfFloatType, format: THREE.RGBAFormat, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false, generateMipmaps: false }); this.a = target(); this.b = target(); this.U = U; this.left = 0;
    this.was = { value: null }; const material = (lamp) => new THREE.RawShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: { ...U, ...things, uCache: this.was, uSlices: { value: slices }, uSources: { value: 3 } }, vertexShader: "in vec3 position; void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }", fragmentShader: FRAG(shadows, lamp), depthTest: false, depthWrite: false });
    this.camera = new THREE.Camera(); this.of = [false, true].map((lamp) => { const s = new THREE.Scene(), q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material(lamp)); q.frustumCulled = false; s.add(q); return s; }); this.ready = [false, false];
  }
  bind() { this.gl.initRenderTarget(this.a); this.gl.initRenderTarget(this.b); this.U.uCache.value = this.a.texture; this.left = 8; }
  // Without the lamp both programs are right (the longer one counts a lamp of no strength): then the one that is translated already. When the lamp goes out in the closing, or before the opening of the night, the page
  // had stood still for 0.6 s until the card knew the shorter one
  get scene() { return this.of[this.U.uStripLight.value.y > 0 || (this.ready[1] && !this.ready[0]) ? 1 : 0]; }
  // something has moved, or the light has: count again. Light goes back and forth between the things, one step per picture; after a few it no longer changes.
  touch(n = 6) { this.left = Math.max(this.left, n); }
  get busy() { return this.left > 0; }
  step(times = 1) {
    if (!this.left) return false; for (let i = 0; i < times && this.left > 0; i++, this.left--) { this.was.value = this.a.texture; this.gl.setRenderTarget(this.b); const s = this.scene; this.gl.render(s, this.camera); this.ready[this.of.indexOf(s)] = true; this.gl.setRenderTarget(null); [this.a, this.b] = [this.b, this.a]; } this.U.uCache.value = this.a.texture; return true;
  }
  dispose() { this.a.dispose(); this.b.dispose(); for (const s of this.of) s.children[0].material.dispose(); }
}
