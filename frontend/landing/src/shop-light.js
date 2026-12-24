// The light of the shop as numbers and small formulas. Written by a script from the 3D model of the shop: do not edit.
// Places and directions are those of the page: x to the right, y up, z towards the visitor, one unit is 100 mm. No dependencies; works in a page, in a worker and in node.
//
// How a colour comes about, everywhere:   screen = toScreen(neutral(paint * light))      neutral is three.js' NeutralToneMapping at exposure 1
//   light on a level surface            = level + sunThrough * power * colour * sin(height) / PI     (three.js: a DirectionalLight of intensity `power` gives exactly the second part)
//   the counter                         : paint LIGHT.paint; `level` is chosen so that the counter without sun has exactly the page colour
export const LIGHT = {"units":"1 = 100 mm; x right, y up, z towards the visitor","page":{"day":[228.0,233.0,231.0],"night":[16.0,27.0,47.0]},"paint":[0.8,0.815,0.805],"hours":[[0.0,22.0,-20.0,0.9,4.8,[1.0,0.8,0.56],[0.86,0.97,1.16]],[0.25,36.0,-26.0,2.0,4.3,[1.0,0.87,0.67],[0.94,1.0,1.09]],[0.5,48.0,-33.0,3.4,4.1,[1.0,0.93,0.8],[1.0,1.0,1.03]],[0.75,33.0,-40.0,5.0,4.5,[1.0,0.86,0.66],[1.02,1.0,0.99]],[1.0,18.0,-47.0,7.0,5.2,[1.0,0.76,0.48],[1.08,0.99,0.92]]],"hoursAre":"t, height and azimuth in degrees, z of the window sill's light on the counter, power, colour of the sun, colour of the sky in the window","window":{"x":-16.0,"sheet":[13.0,15.0],"opening":[8.8,11.2],"columns":3,"rows":4,"bar":0.34,"plant":5.0,"leaf":0.86,"leafDown":0.3,"slat":[0.8,0.2],"disc":0.58,"perUnit":34.133},"wallPane":{"x":-6.2,"y":6.4,"w":7.6,"h":6.0,"z":-15.0},"street":{"height":30.0,"azimuth":-30.0,"z":2.8,"power":0.16,"colour":[0.62,0.78,1.0]},"car":{"height":[13,5],"azimuth":[34,-68],"z":[-1.5,5.0],"power":0.85,"colour":[1,0.93,0.8],"is":"u from 0 to 1: height = 13 + 5 sin(PI u), azimuth = 34 - 68 u, z = -1.5 + 5 u, power = 0.85 sin(PI u)^0.7"},"lamp":{"at":[[0.5,10.8,4.5],[0.3,10.8,4.5]],"size":[[12.6,0.22],[8.6,0.22]],"aimZ":0.4,"given":{"size":[12.0,6.0],"at":[4.2,17.0],"aim":[-0.2,3.0],"share":0.16},"power":1680.0,"colour":[0.95,0.985,1.0],"tube":"seen directly white; in chrome 46 times as bright as white","areFor":"[wide, phone]","page":{"dx":-0.3,"z":2.1,"length":0.5,"radius":0.74,"power":28.56,"colour":[0.56,0.8,1.15]}},"room":{"w":256,"h":128,"max":[0.46714,6.0,3.0,3.0,3.0,13.52054],"dayTint":[0.965,1.0,1.02],"farTint":[0.9282,1.0,2.5005],"dayTop":[0.33174,0.34377,0.35064],"windowTop":0.75944,"nightTop":[0.706,0.82588,1.07744],"dayWall":[0.14187,0.14702,0.14996],"windowWall":0.50343,"nightWall":[0.4773,0.56506,0.74982]},"goods":{"back":0.55,"mirror":[4.0,0.0,0.5],"is":"for the things on the counter only, never for the counter itself. back: how much of the counter's light reaches them from below (1 would be all). mirror: under the lamp, what shines sees whatever lies towards the visitor this many times as bright; it begins at the second number (z of the direction the mirror looks) and is complete at the third"},"onThePage":{"tint":0.35,"warm":[1.2,0.66,0.2],"veil":[120.0,151.0,203.0]},"sizes":{"1536x816":{"sill":-5.5706,"pool":[-0.9882,4.5824],"lampAt":[0.5,10.8,4.5],"lampSize":[12.6,0.22],"floor":-1.05,"z":[0.662,0.777,0.94,1.134,1.345,1.555,1.765,1.99,2.227,2.471,2.721,2.975,3.238,3.511,3.794,4.088,4.42,4.794,5.174,5.517,5.77]},"1440x900":{"sill":-4.2814,"pool":[-0.5289,3.7525],"lampAt":[0.5,10.8,4.5],"lampSize":[12.6,0.22],"floor":-1.05,"z":[0.241,0.329,0.455,0.605,0.768,0.93,1.092,1.266,1.448,1.637,1.829,2.026,2.229,2.44,2.658,2.885,3.141,3.43,3.724,3.988,4.184]},"1920x1080":{"sill":-5.6,"pool":[-0.7766,4.8234],"lampAt":[0.5,10.8,4.5],"lampSize":[12.6,0.22],"floor":-1.05,"z":[0.908,1.019,1.176,1.365,1.57,1.773,1.977,2.195,2.423,2.661,2.902,3.149,3.404,3.668,3.942,4.228,4.549,4.911,5.28,5.612,5.857]},"390x844":{"sill":-3.9,"pool":[0.15,4.05],"lampAt":[0.3,10.8,4.5],"lampSize":[8.6,0.22],"floor":-0.8,"z":[0.9,1.045,1.246,1.486,1.743,2.0,2.258,2.529,2.811,3.102,3.4,3.701,4.006,4.322,4.651,5.0,5.406,5.867,6.325,6.722,7.0]}}};

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), smooth = (v) => { v = clamp(v); return v * v * (3 - 2 * v); }, rad = Math.PI / 180;

// ---- colour. Colours are [r, g, b]
export const toLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
export const toScreen = (v) => { v = clamp(v); return v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055; };
export function neutral(c) {
  const x = Math.min(...c), off = x < 0.08 ? x - 6.25 * x * x : 0.04, d = c.map((v) => v - off), p = Math.max(...d); if (p < 0.76) return d;
  const n = 1 - 0.0576 / (p + 0.24 - 0.76), g = 1 - 1 / (0.15 * (p - n) + 1); return d.map((v) => (v * n / p) * (1 - g) + n * g);
}
export function beforeCurve(screen) { // the light that the curve turns into this screen colour (0..255)
  const want = screen.map((v) => toLinear(v / 255)); let x = [...want]; for (let i = 0; i < 400; i++) { const n = neutral(x); x = x.map((v, k) => v + (want[k] - n[k]) * 0.5); } return x;
}
export const pageColour = (night) => LIGHT.page.day.map((v, i) => Math.round(v + (LIGHT.page.night[i] - v) * night)); // 0..255; night 0..1
export const levelOf = (night) => beforeCurve(pageColour(night)).map((v, i) => v / LIGHT.paint[i]);                  // the light of the room on the level counter

// ---- the hour. t: 0 morning, 0.5 noon, 1 late afternoon
export function day(t) {
  t = clamp(t); const H = LIGHT.hours, n = H.length, k = Math.min(n - 2, Math.floor(t * (n - 1))), u = t * (n - 1) - k, row = (i) => H[clamp(i, 0, n - 1)].slice(1).flat(), [a, b, c, d] = [-1, 0, 1, 2].map((i) => row(k + i));
  const v = b.map((p, i) => { const m1 = (c[i] - a[i]) / 2, m2 = (d[i] - p) / 2; return (2 * u ** 3 - 3 * u * u + 1) * p + (u ** 3 - 2 * u * u + u) * m1 + (-2 * u ** 3 + 3 * u * u) * c[i] + (u ** 3 - u * u) * m2; });
  return { height: v[0], azimuth: v[1], z: v[2], power: v[3], colour: v.slice(4, 7), sky: v.slice(7, 10) };
}
export const wayOf = (height, azimuth) => [Math.cos(height * rad) * Math.cos(azimuth * rad), -Math.sin(height * rad), Math.cos(height * rad) * Math.sin(azimuth * rad)]; // the way the light travels

// ---- where the window stands. It keeps its light away from the words, whatever the size of the browser window is.
// view: the page's camera of the first screen { t, yaw, pitch, fov, s, cx, cy }, h: height of its picture, floor: height of the counter, words: [[x, y, w, h], ...] in pixels, narrow: the phone
export function fit(view, h, floor, words, narrow) {
  const a = view.yaw * rad, p = view.pitch * rad, far = h / 2 / (view.s * Math.tan((view.fov * rad) / 2)), back = [Math.sin(a) * Math.cos(p), Math.sin(p), Math.cos(a) * Math.cos(p)], right = [Math.cos(a), 0, -Math.sin(a)];
  const up = [back[1] * right[2] - back[2] * right[1], back[2] * right[0] - back[0] * right[2], back[0] * right[1] - back[1] * right[0]], eye = view.t.map((v, i) => v + back[i] * far);
  const on = (x, y) => { const d = back.map((v, i) => -v + (right[i] * (x - view.cx)) / view.s / far - (up[i] * (y - view.cy)) / view.s / far), k = (floor - eye[1]) / d[1]; return [eye[0] + d[0] * k, eye[2] + d[2] * k]; };
  let sill = narrow ? -3.9 : -5.6; const keep = [];
  if (!narrow) for (const [x, y, w, q] of words) {
    if (x < 500) for (const v of [y - 4, y + q / 2, y + q + 4]) { const c = on(x + w + 26, v); if (c[1] > -2.2) sill = Math.max(sill, c[0]); }
    for (const u of [x - 10, x + w + 10]) for (const v of [y - 8, y + q + 8]) keep.push(on(u, v));
  }
  const front = keep.filter((c) => c[1] > 0 && c[0] > sill).map((c) => c[0]), end = front.length ? Math.min(...front) : narrow ? 4.2 : 3.6;
  return { sill, keep, floor, narrow: !!narrow, pool: [(sill + end) / 2, (end - sill) / 2] };
}
function sillZ(d, f) {
  const t = Math.tan(d.azimuth * rad), half = LIGHT.window.opening[0] / 2 + 0.4; let lo = -99, hi = 99;
  for (const [x, z] of f.keep) if (x > f.sill) { const k = (x - f.sill) * t; if (z < 0) lo = Math.max(lo, z + half - k); else hi = Math.min(hi, z - half - k); }
  return lo > -99 && hi < 99 ? (lo + hi) / 2 : lo > -99 ? Math.max(d.z, lo) : d.z;
}
// The window for one direction of light. at, leaf: for sunThrough. wall, wallSize: the second pane, whose light lies on the back wall (places side and people).
function aim(d, f, free) {
  const W = LIGHT.window, w = LIGHT.wallPane, way = wayOf(d.height, d.azimuth), k = (f.sill - W.x) / way[0], back = W.plant / way[0], q = (w.x - W.x) / way[0];
  return { way, at: [(free ?? sillZ(d, f)) - way[2] * k, -way[1] * k + W.opening[1] / 2], leaf: [(-way[2] * back) / W.sheet[0], (-way[1] * back) / W.sheet[1] - W.leafDown],
    wall: [w.z - way[2] * q, w.y - f.floor - way[1] * q], wallSize: [(w.w * Math.abs(way[2] / way[0]) * W.sheet[0]) / W.opening[0], (w.h * W.sheet[1]) / W.opening[1]] };
}

// Everything the shaders need for one moment. night 0..1 (the theme switch), lamp, street, shutter 0..1, slats 0..1 (slits of light in the shutter), car: outside 0..1 none
export function moment({ t = 0.15, night = 0, lamp = 1, street = 1, car = -1, shutter = 1, slats = 0, fit: f }) {
  const d = day(t), late = smooth((night - 0.14) / 0.86), inDay = night < 0.86, S = LIGHT.street, sun = inDay ? { ...aim(d, f), power: d.power * (1 - smooth(night / 0.86)), colour: d.colour } : { ...aim(S, f), power: S.power * smooth((night - 0.86) / 0.14) * street, colour: S.colour };
  const on = car >= 0 && car <= 1 && late > 0, u = clamp(car), c = LIGHT.car;
  const level = levelOf(night), R = LIGHT.room, G = LIGHT.lamp, P = G.page, k = late * lamp, narrow = f.narrow ? 1 : 0, at = G.at[narrow], high = at[1] - f.floor, wide = f.pool[1] * P.radius, T = wide / high, strength = (P.power / (Math.PI * high) ** 2) * (T / (T - Math.atan(T))) * k;
  // a wall that faces the visitor gets less of the room than the counter; painted like this it has the page colour, too
  const wallPaint = level.map((v, i) => beforeCurve(pageColour(night))[i] / (((R.dayWall[i] + d.sky[i] * R.windowWall) / (R.dayTop[i] + d.sky[i] * R.windowTop) * (1 - late) + (R.nightWall[i] / R.nightTop[i]) * late) * v));
  const w = LIGHT.onThePage.warm, warm = inDay ? 1 + ((w[0] * Math.max(0, w[1] - d.colour[2])) / w[2]) * (1 - smooth(night / 0.86)) : 1;   // how strongly the counter shows the sun's colour: more, the lower it stands
  const g = LIGHT.goods;
  return { page: pageColour(night), level, wallPaint, sky: d.sky, late, sun, warm, shutter, slats, lamp: k,
    back: g.back, mirror: { times: 1 + (g.mirror[0] - 1) * k, from: g.mirror[1], to: g.mirror[2] },   // for the goods, the shelf, the basket and the box: only this share of the counter's light comes up to them (that gives a can a dark side); and in a mirror everything towards the visitor (direction z from .. to, smoothstep) is `times` as bright under the lamp (or the steel bottoms in the basket are black holes)
    strip: { at, aim: [at[0], 0, G.aimZ], size: G.size[narrow], colour: G.colour, radiance: (G.power / (Math.PI * G.size[narrow][0] * G.size[narrow][1])) * k },   // three.js: RectAreaLight(colour, radiance, size[0], size[1]). For the goods and the shelf, not for the counter
    given: { at: [at[0], ...G.given.at], aim: [at[0], ...G.given.aim], size: G.given.size, colour: G.colour, radiance: (G.power * G.given.share / (Math.PI * G.given.size[0] * G.given.size[1])) * k },   // a second RectAreaLight, weak and wide, from the visitor's side: what the counter gives back of the lamp. For the goods and the shelf only; without it everything that looks to the visitor (lids in the basket) is black at night
    pool: { at: [f.pool[0] + P.dx, P.z], length: f.pool[1] * P.length, radius: wide, high, light: P.colour.map((c) => c * strength) },                              // what the lamp gives the counter, over PI
    car: { ...aim({ height: c.height[0] + c.height[1] * Math.sin(Math.PI * u), azimuth: c.azimuth[0] + c.azimuth[1] * u }, f, c.z[0] + c.z[1] * u), power: on ? c.power * Math.sin(Math.PI * u) ** 0.7 * late : 0, colour: c.colour } };
}

// ---- the room all round, for the soft light and for what shines: a picture 256 x 128 (equirectangular as in three.js, first row at the bottom), four numbers a pixel.
// tiles: the grey values 0..255 of the picture of the room, rows from the top (draw it on a canvas, take every fourth number of getImageData)
export function room(tiles, { sky, late, level }, out) {
  const R = LIGHT.room, W = R.w, H = R.h, get = (tile, x, y) => (tiles[(tile * H + (H - 1 - y)) * W + x] / 255) ** 2 * R.max[tile], top = [0, 1, 2].map((i) => R.dayTop[i] + sky[i] * R.windowTop); out ??= new Float32Array(W * H * 4);
  for (let y = 0, k = 0; y < H; y++) for (let x = 0; x < W; x++, k += 4) {
    const walls = get(0, x, y), win = get(1, x, y), far = get(5, x, y);
    for (let i = 0; i < 3; i++) out[k + i] = (((walls * R.dayTint[i] + win * sky[i]) / top[i]) * (1 - late) + ((get(2 + i, x, y) + far * R.farTint[i]) / R.nightTop[i]) * late) * level[i];
    out[k + 3] = 1;
  }
  return out;
}

// ---- for the shaders. uPane: the picture of the window (red: glass or frame, green: the plant behind it), as plain numbers (not sRGB), with mipmaps, not repeated
const put = (s, o) => Object.entries(o).reduce((t, [k, v]) => t.replaceAll(k, v), s), W = LIGHT.window;
export const SUN_GLSL = put(/* glsl */ `
uniform sampler2D uPane; uniform float uShutter, uSlats, uCounter, uWallOn;
uniform vec3 uSunWay; uniform vec4 uSunPane, uSunWall;   // moment().sun: way; at.xy leaf.xy; wall.xy wallSize.xy
uniform vec3 uCarWay; uniform vec4 uCarPane;             // moment().car: way; at.xy leaf.xy
// What the shutter lets through at the height y of the opening: everything under its lower edge, and thin lines between its slats, made soft over blur units
float lifted(float y, float blur) {
  float d = y + OPEN_H * 0.5 + 0.5 - uShutter * (OPEN_H + 1.0), at = abs(fract(d / SLAT_H + 0.5) - 0.5) * SLAT_H, b = max(blur * 0.43, 0.004), h = uSlats * SLIT_H * 0.5;
  return max(clamp(0.5 - (d + 0.125) / max(0.25, blur), 0.0, 1.0), step(SLAT_H * 0.5, d) * max(0.0, min(at + b, h) - max(at - b, -h)) / (2.0 * b));
}
float throughPane(vec3 p, vec3 way, vec4 at, vec4 wall, float wallOn, float disc) {
  float far = (p.x - X_WALL) / way.x; vec3 hole = p - way * far; vec2 h = vec2(hole.z, hole.y - uCounter), s = h - at.xy, uv = s / SHEET + 0.5, wv = (h - wall.xy) / wall.zw + 0.5;   // where this light came through the wall with the window
  float blur = far * disc, soft = log2(max(1.0, blur * 0.5 * PER_UNIT));
  float glass = textureLod(uPane, uv, soft).r * (1.0 - LEAF * textureLod(uPane, uv + at.zw, soft).g) * lifted(s.y, blur) * step(abs(uv.x - 0.5), 0.5) * step(abs(uv.y - 0.5), 0.5);
  return far > 0.0 ? max(glass, textureLod(uPane, wv, 1.0).r * wallOn * lifted((wv.y - 0.5) * SHEET_H, 0.0) * step(abs(wv.x - 0.5), 0.5) * step(abs(wv.y - 0.5), 0.5)) : 0.0;
}
// How much of the sun (or, at night, of the street lamp) and of the passing car reaches p. uCounter: the height of the counter; uWallOn: 1 in the places side and people
float sunThrough(vec3 p) { return throughPane(p, uSunWay, uSunPane, uSunWall, uWallOn, SUN_DISC); }
float carThrough(vec3 p) { return throughPane(p, uCarWay, uCarPane, vec4(0.0, 0.0, 1.0, 1.0), 0.0, 0.0314); }
`, { X_WALL: `(${W.x.toFixed(2)})`, SHEET_H: W.sheet[1].toFixed(3), SLAT_H: W.slat[0].toFixed(3), SLIT_H: W.slat[1].toFixed(3), SHEET: `vec2(${W.sheet.map((v) => v.toFixed(3))})`, PER_UNIT: W.perUnit.toFixed(3), OPEN_H: W.opening[1].toFixed(3), LEAF: W.leaf.toFixed(3), SUN_DISC: (W.disc * rad).toFixed(6) });

// The counter: no standard material, but these lines, so that it is exactly the page colour where nothing happens. They need SUN_GLSL before them.
//   vec3 light = uLevel * room + (sunThrough(p) * uSunLight * -uSunWay.y + carThrough(p) * uCarLight * -uCarWay.y) * free + poolOn(p.xz) * uPoolLight * freeOfLamp;      room, free: what the things leave (0..1)
//   gl_FragColor = vec4(uPaint * light, 1.0);  #include <tonemapping_fragment>  #include <colorspace_fragment>  gl_FragColor.rgb = likePage(gl_FragColor.rgb);
export const COUNTER_GLSL = put(/* glsl */ `
uniform vec3 uPaint, uLevel, uSunLight, uCarLight, uPoolLight, uPage; uniform vec4 uPool; uniform float uPoolHigh, uNight, uWarm;   // uSunLight = colour * power / PI; uPool: at.xy, length, radius; uPage: page colour, 0..1, as on the screen
float poolOn(vec2 q) { float s = 0.0, k = uPoolHigh * uPoolHigh; for (int i = 0; i < 5; i++) { float r = length(q - uPool.xy - vec2((float(i) - 2.0) * 0.2 * uPool.z, 0.0)), f = k / (k + r * r); s += max(0.0, 1.0 - r / uPool.w) * f * f; } return s * 0.2; }
// Shade on the page is the page's own colour, only darker, and weak light at night is a thin veil of one colour: goods do not stain the page. The sun keeps its colour, and a low sun shows more of it (uWarm).
vec3 likePage(vec3 c) {
  const vec3 W = vec3(0.2126, 0.7152, 0.0722), VEIL = VEIL_; float r = dot(c, W) / dot(uPage, W), x = smoothstep(0.6, 1.0, uNight), hue = TINT_ * (1.0 - 0.75 * x), own = clamp((r - 1.015 - 0.7 * x) / (0.05 + 2.2 * x), 0.0, 1.0) * (1.0 - hue) + hue; own *= 1.0 + (uWarm - 1.0) * clamp((r - 1.015) / 0.05, 0.0, 1.0); vec3 plain = uPage * r;
  if (r > 1.0) plain = mix(plain, uPage + (VEIL - uPage) * clamp((r - 1.0) / (dot(VEIL, W) / dot(uPage, W) - 1.0), 0.0, 1.6), x);
  return mix(plain, c, own);
}`, { VEIL_: `vec3(${LIGHT.onThePage.veil.map((v) => (v / 255).toFixed(4))})`, TINT_: LIGHT.onThePage.tint.toFixed(3) });

// The uniforms of both, filled from a moment (values are plain arrays and numbers; wrap them for your library)
export const uniformsOf = (m, floor, inRoom) => ({ uShutter: m.shutter, uSlats: m.slats, uCounter: floor, uWallOn: inRoom ? 1 : 0, uSunWay: m.sun.way, uSunPane: [...m.sun.at, ...m.sun.leaf], uSunWall: [...m.sun.wall, ...m.sun.wallSize], uCarWay: m.car.way, uCarPane: [...m.car.at, ...m.car.leaf],
  uPaint: LIGHT.paint, uLevel: m.level, uSunLight: m.sun.colour.map((v) => (v * m.sun.power) / Math.PI), uCarLight: m.car.colour.map((v) => (v * m.car.power) / Math.PI), uPoolLight: m.pool.light, uPool: [...m.pool.at, m.pool.length, m.pool.radius], uPoolHigh: m.pool.high, uWarm: m.warm, uPage: m.page.map((v) => v / 255), uNight: m.late > 0 || m.page[0] < LIGHT.page.day[0] ? (LIGHT.page.day[0] - m.page[0]) / (LIGHT.page.day[0] - LIGHT.page.night[0]) : 0 });
