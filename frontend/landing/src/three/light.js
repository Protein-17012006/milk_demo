// The light of the shop at one moment: hour of the day, day or night, lamp, passing car, shutter. Fills the numbers all shaders share (U). The formulas are shop-light.js, as they came from Blender.
import * as THREE from "three";
import * as A from "../shop-light.js";
import { HEAD, PANE } from "./glsl.js";

// An ordinary moment. A place names only what is different (places/place.js, "light"); whatever it does not name goes back to this by itself.
export const PLAIN = {
  t: 0.15, // the hour: 0 morning, 0.5 noon, 1 late afternoon
  night: 0, // 0 day, 1 night: comes from the visitor's theme or from the mood of the place
  shutter: 1,
  slats: 0, // how far the shutter is up; how much light comes through its slits
  slat: [0.8, 0.2], // height of a slat, of a slit (100 mm)
  lamp: 1,
  street: 1, // the strip lamp (only burns at night), the street lamp outside
  car: -1, // a passing car: 0..1 on its way, outside of that none
  room: 0, // 1: the counter is a piece of furniture, the light also falls on the wall behind (the director sets it)
  sill: null, // where the patch of the window begins on the counter (x); null: right of the words, as light.fit has found it
  wall: null, // where the patch of the second pane lies on the wall: [x, y, w, h] in page units; null: as shop-light.js has it
  skirting: 1, // the bright line along the foot of the wall; 0: none (How it works, where it would run behind the words)
  screen: null, // the telephone's lit screen: { at: [lower left, lower right, upper right, upper left] as seen from its lit side, light: [r, g, b] linear }
  page: null, // the page colour [r, g, b] 0..255, if it is not simply between day and night (the closing's blue hour); comes from the mood of the place
  moment: null, // a whole moment of its own instead of A.moment: { key, make(A, now, fit, narrow) }; it is asked again when key changes (evening/light.js: doorMoment)
};

const v2 = () => new THREE.Vector2(),
  v3 = () => new THREE.Vector3(),
  v4 = () => new THREE.Vector4(),
  val = (value) => ({ value });
export const U = {
  uSun: val(null),
  uSunU: val(v4()),
  uSunV: val(v4()),
  uCarU: val(v4()),
  uCarV: val(v4()),
  uSoft: val(v2()),
  uPane: val(null),
  uShutter: val(1),
  uSlats: val(0),
  uCounter: val(-1.05),
  uWallOn: val(0),
  uSunWay: val(v3()),
  uSunPane: val(v4()),
  uSunWall: val(v4()),
  uCarWay: val(v3()),
  uCarPane: val(v4()),
  uPaint: val(v3()),
  uLevel: val(v3()),
  uSunLight: val(v3()),
  uCarLight: val(v3()),
  uPoolLight: val(v3()),
  uPool: val(v4()),
  uPoolHigh: val(10),
  uWarm: val(1),
  uPage: val(v3()),
  uNight: val(0),
  uMirror: val(null),
  uSky: val(null), // the room for what shines, the room in sums
  uRead: val(new THREE.Vector4(0, 0, 0.012, 0)),
  uReadMark: val(new THREE.Color("#f0630f")),
  uReadDpr: val(1),
  uReadFront: val(1.7),
  uTickets: val(Array.from({ length: 6 }, () => new THREE.Vector2(0, 0))), // the line of light of a reading (scan/light-line.js); the paper tickets: where, and how much each one brightens when its product is pointed at
  uCache: val(null),
  uBoard: val(new THREE.Vector4(5.1, 0.03, 1.365, 0.9)),
  uBoxAt: val(v4()),
  uBoxSize: val(new THREE.Vector4(0.8, 2.52, 1.2, 0)),
  uStill: val(null),
  uStillAt: val(new THREE.Vector4(-9, -7, 19, 15)),
  uStillEmpty: val(null),
  uBack: val(null),
  uFull: val(1),
  uAlong: val(new THREE.Vector4(0.18, 1.6, 0.3, 0.6)), // the weak light of the lamp round the foot of the shelf (glsl.js, byLamp): how strong (1: as the middle of the patch under the basket), how far, from where; how dark it is right under its feet
  uFall: val(v3()), // how that light runs out towards the lower right corner of the first screen: x and z times these, and a third number: 0 where it begins to fall, 1 where nothing is left (FALL)
  uFine: val(null),
  uFineAt: val(new THREE.Vector4(-5, 0.6, 8.8, 5.6)),
  uDyn: val(new THREE.Vector4(-4.6, 1.2, 7.2, 4.8)),
  uShadow: val(null),
  uDepth: val(null),
  uShadowAt: val(new THREE.Matrix4()),
  uShadowPx: val(v4()),
  uTurn: val(0),
  uStripAt: val(v4()),
  uStripAim: val(v4()),
  uStripLight: val(v3()),
  uTube: val(0),
  uGivenAt: val(v4()),
  uGivenAim: val(v4()),
  uGivenLight: val(v3()),
  uGivenSize: val(v2()),
  // without effect until a place uses them: size of slat and slit; the telephone's screen as a lamp; the shade of a person on the wall behind (a small picture: red by day, green by night), and where it lies (x, y, w, h; w 0: nobody)
  uSlat: val(new THREE.Vector2(0.8, 0.2)),
  uScreen: val(Array.from({ length: 4 }, () => new THREE.Vector3())),
  uScreenLight: val(v3()),
  uPerson: val(null),
  uPersonAt: val(v4()),
  uSkirting: val(1),
  uQuiet: val(null),
  uQuietWas: val(null),
  uQuietK: val(1), // where the words are; where they had been, and how far the one has taken the place of the other (light.quiet)
  uView: val(new THREE.Vector4(1, 1, 1, 1)),
  uPart: val(v4()), // a small drawing of a part of the window (the squares over the head): where it begins (0..1 from the lower left) and how much of the window one of its pixels is; z 0: the whole window
  uWallPaint: val(v3()),
  uUnder: val(v3()),
  uTop: val(v4()),
  uEdge: val(0),
  uSunOn: val(1),
  uByCar: val(0), // over 1: the shadow picture is seen along the light of a passing car, not along the sun or the street lamp (materials.js, sunAt)
  uDim: val(1), // how bright the room is for the foot of the colour curve of goods, shelf and basket (glsl.js, neutralIn): 1 with sun or lamp, 0.2 in the dark
  uLooks: val(1), // how often one pixel of a wire looks at its light (quality.js, looks). At rest, too: with one look the first of the shifted pictures were a rope for a moment
  uMoves: val(1), // 1 while something moves, 0 in the finished picture (stage.js, add)
  uLook: val(0),
  uGoods: val(new THREE.Vector4(0.55, 1, 0, 0.5)), // uGoods: for the things only: share of the counter's light that comes up to them | how much brighter a mirror sees the visitor's side, from where, to where
};
const blank = (r, g, b, a = 255) => {
  const t = new THREE.DataTexture(new Uint8Array([r, g, b, a]), 1, 1);
  t.needsUpdate = true;
  return t;
};
const WHITE = blank(232, 232, 232),
  FAR = blank(255, 255, 255),
  NONE = blank(0, 0, 0); // 232 = 1 in the pictures of shade (they go up to 1.1)
Object.assign(U.uStill, { value: WHITE });
Object.assign(U.uStillEmpty, { value: WHITE });
Object.assign(U.uFine, { value: WHITE });
U.uBack.value = NONE;
U.uQuiet.value = U.uQuietWas.value = FAR;
U.uPerson.value = FAR;

const alike = (a, b) => {
  if (a === b) return true;
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((v, i) => alike(v, b[i]));
  return !!a && !!b && typeof a === "object" && typeof b === "object" && ("key" in a ? a.key === b.key : Object.keys(a).every((k) => alike(a[k], b[k])));
};
// Two whole moments, number by number: for a flight between two places of which one makes its moment itself. a, b: the light of two looks. -> what "moment" of a look can be
const deep = (a, b, k) => {
  if (typeof a === "number" && typeof b === "number") return a + (b - a) * k;
  if (Array.isArray(a) && Array.isArray(b)) return a.map((v, i) => deep(v, b[i], k));
  return a && b && typeof a === "object" ? Object.fromEntries(Object.keys(b).map((n) => [n, n in a ? deep(a[n], b[n], k) : b[n]])) : b;
};
// the moment of these numbers, with whatever the place moves itself: the window along the counter (sill), its patch on the wall
const own = (n, f, narrow) => {
  const m = n.moment ? n.moment.make(A, n, f, narrow) : A.moment({ ...n, fit: n.sill === null || n.sill === undefined ? f : { ...f, sill: n.sill, keep: [] } });
  if (n.wall) [m.sun.wall, m.sun.wallSize] = wallPatch(m.sun.way, n.wall, f.floor);
  if (n.page) {
    m.page = n.page;
    m.level = A.beforeCurve(n.page).map((v, i) => v / A.LIGHT.paint[i]);
  } // a page colour of its own: the counter without sun has to be that colour, or one would see where the picture begins
  return m;
};
export const mixMoments = (a, b, k) => ({
  key: `${k.toFixed(4)} ${a.moment?.key ?? a.t} ${b.moment?.key ?? b.t} ${a.night} ${b.night}`,
  make: (_, n, f, narrow) => deep(own(a, f, narrow), own(b, f, narrow), k),
});

// The second pane, whose light lies on the back wall: put it where a place wants it (page units: middle x and y, width, height)
const wallPatch = (way, [x, y, w, h], floor) => {
  const W = A.LIGHT.window,
    k = (x - W.x) / way[0];
  return [
    [A.LIGHT.wallPane.z - way[2] * k, y - floor - way[1] * k],
    [(w * Math.abs(way[2] / way[0]) * W.sheet[0]) / W.opening[0], (h * W.sheet[1]) / W.opening[1]],
  ];
};

// The two links of the first screen stand in its lower right corner, on the counter. They come and go under the visitor's hand, and no light changes for that: it is laid out once, the same way in every window, and lies on the
// counter like everything else, so it goes along with every view. (By night it had been cut out round the words: a hole in the shape of a line of letters, and half the light there went out with the first can.)
// FALL: the lamp's light runs out towards that corner in one long fall. FREE: the light of the shop window ends before this place on the counter (x, z)
const FALL = [0.145, 0.25, -0.6465],
  FREE = [3.594, 2.324];
const LEVELS = 32,
  ROUND = 64,
  PX = 512;
export class Light {
  constructor(gl) {
    this.nowhere = FAR;
    this.gl = gl;
    this.now = { ...PLAIN };
    this.words = [];
    this.version = 0;
    this.programs();
  }
  // pictures of the room and the window, once
  async load(pack) {
    const im = await pack.picture("phong"),
      cv = Object.assign(document.createElement("canvas"), { width: im.width, height: im.height }),
      c = cv.getContext("2d", { willReadFrequently: true });
    c.drawImage(im, 0, 0);
    const px = c.getImageData(0, 0, im.width, im.height).data,
      tiles = new Uint8Array(im.width * im.height);
    for (let i = 0; i < tiles.length; i++) tiles[i] = px[4 * i];
    this.sums(tiles);
    U.uPane.value = await pack.texture("cua-so", { up: true });
    U.uPane.value.wrapS = U.uPane.value.wrapT = THREE.ClampToEdgeWrapping;
    const t = [await pack.texture("guong-ngay", { mips: false, repeat: true, sharp: 1 }), await pack.texture("guong-dem", { mips: false, repeat: true, sharp: 1 })];
    this.mix.uA.value = t[0];
    this.mix.uB.value = t[1];
    this.loaded = this.due = true;
  }
  // two small programs: the room for what shines, mixed for the moment, and the window with bars, plant and shutter. They need no picture to be translated
  programs() {
    this.mirror = new THREE.WebGLRenderTarget(128, 384, {
      type: THREE.HalfFloatType,
      minFilter: THREE.LinearFilter,
      magFilter: THREE.LinearFilter,
      wrapS: THREE.RepeatWrapping,
      depthBuffer: false,
      generateMipmaps: false,
    });
    U.uMirror.value = this.mirror.texture;
    this.mix = { uA: { value: null }, uB: { value: null }, uK: { value: [v3(), v3(), v3(), v3()] } };
    const m = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3,
      uniforms: this.mix,
      depthTest: false,
      depthWrite: false,
      vertexShader: "in vec3 position; out vec2 vUv; void main() { vUv = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }",
      fragmentShader:
        HEAD +
        `uniform sampler2D uA, uB; uniform vec3 uK[4]; in vec2 vUv; out vec4 color; void main() { vec3 a = textureLod(uA, vUv, 0.0).rgb, b = textureLod(uB, vUv, 0.0).rgb; a *= a; b *= b; color = vec4(a.r * uK[0] + a.g * uK[1] + a.b * uK[2] + b * uK[3], 1.0); }`,
    });
    this.scene = new THREE.Scene();
    const q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m);
    q.frustumCulled = false;
    this.scene.add(q);
    // the window with bars, plant and shutter, as the sun and as a car shine through it
    this.gobo = new THREE.WebGLRenderTarget(PX, PX, {
      format: THREE.RGFormat,
      minFilter: THREE.LinearMipmapLinearFilter,
      magFilter: THREE.LinearFilter,
      depthBuffer: false,
      generateMipmaps: true,
    });
    U.uSun.value = this.gobo.texture;
    const g = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3,
      uniforms: U,
      depthTest: false,
      depthWrite: false,
      vertexShader: m.vertexShader,
      fragmentShader:
        HEAD +
        PANE +
        `in vec2 vUv; out vec4 color; float open_(vec4 at, float blur) { vec2 uv = vUv; return textureLod(uPane, uv, 0.0).r * (1.0 - LEAF_ * textureLod(uPane, uv + at.zw, 0.0).g) * lifted((uv.y - 0.5) * SIZE_, blur); } void main() { color = vec4(open_(uSunPane, 0.2), open_(uCarPane, 0.6), 0.0, 1.0); }`
          .replace("LEAF_", A.LIGHT.window.leaf.toFixed(3))
          .replace("SIZE_", A.LIGHT.window.sheet[1].toFixed(1)),
    });
    this.scene2 = new THREE.Scene();
    const q2 = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), g);
    q2.frustumCulled = false;
    this.scene2.add(q2);
    this.camera = new THREE.Camera();
    this.half = new Uint16Array(ROUND * LEVELS * 2 * 4);
    this.half.fill(THREE.DataUtils.toHalfFloat(1));
    this.sky = new THREE.DataTexture(this.half, ROUND, LEVELS * 2, THREE.RGBAFormat, THREE.HalfFloatType);
    this.sky.minFilter = this.sky.magFilter = THREE.LinearFilter;
    this.sky.wrapS = THREE.RepeatWrapping;
    U.uSky.value = this.sky;
  }
  // Running sums over the height: how much light comes from above a given height, per direction round, weighted for an upright face (A) and for a level one (B). One table per grey picture.
  sums(tiles) {
    const { w: W, h: H, max } = A.LIGHT.room,
      per = W / ROUND,
      d = Math.PI / H;
    this.low = max.map((top, t) => {
      let s = 0,
        n = 0;
      for (let y = H / 2; y < H; y++) {
        const w = Math.cos((0.5 - (y + 0.5) / H) * Math.PI) ** 2;
        for (let x = 0; x < W; x++) {
          s += w * (tiles[(t * H + y) * W + x] / 255) ** 2 * top;
          n += w;
        }
      }
      return s / n;
    }); // the dim lower half of the room, as an upright face sees it
    // how much every height counts for every row of a table (the same for all directions, so it is found once: finding it took 0.15 s when it was done for each of them)
    const weights = [
      [0, (h) => (h + Math.sin(h) * Math.cos(h)) * (2 / Math.PI), (h) => Math.cos(h) ** 2, 4 / Math.PI],
      [LEVELS, (h) => Math.sin(h) ** 2, (h) => Math.sin(h) * Math.cos(h), 2],
    ].flatMap(([half, share, weigh, full]) =>
      Array.from({ length: LEVELS }, (_, k) => {
        const g = k / (LEVELS - 1),
          w = new Float64Array(H / 2);
        let lo = 0,
          hi = Math.PI / 2;
        for (let i = 0; i < 24; i++) {
          const m = (lo + hi) / 2;
          if (share(m) < g) lo = m;
          else hi = m;
        }
        for (let y = 0; y < H / 2; y++) {
          const h1 = (0.5 - y / H) * Math.PI,
            h0 = h1 - d,
            part = Math.min(1, Math.max(0, (h1 - lo) / d));
          if (part > 0) w[y] = weigh(h1 - (d * part) / 2) * d * part;
          if (h0 < lo) break;
        }
        return { row: half + k, w, full };
      }),
    );
    this.tables = max.map((top, t) => {
      const out = new Float32Array(ROUND * LEVELS * 2);
      for (let x = 0; x < ROUND; x++) {
        const L = new Float64Array(H / 2);
        for (let y = 0; y < H / 2; y++) {
          let s = 0;
          for (let k = 0; k < per; k++) s += (tiles[(t * H + y) * W + x * per + k] / 255) ** 2 * top;
          L[y] = s / per;
        } // y 0 is straight up
        for (const { row, w, full } of weights) {
          let s = 0;
          for (let y = 0; y < H / 2; y++) s += L[y] * w[y];
          out[row * ROUND + x] = s * full;
        }
      }
      return out;
    });
  }
  // once per size of the window: where the shop window stands, so that its light keeps off the words. view: the first screen
  fit(view, h, floor, words, narrow) {
    this.f = A.fit(view, h, floor, words.filter((b) => !b[4]), narrow);
    if (!narrow) this.f.keep.push(FREE);
    U.uCounter.value = floor;
    U.uFall.value.set(...(narrow ? [0, 0, 0] : FALL));
    this.narrow = narrow;
    this.apply();
  }
  // the graphics were away: the map of the words is made anew, the old one is only forgotten (disposing of it would be a message in the console)
  renew() {
    U.uQuiet.value = U.uQuietWas.value = FAR;
    U.uQuietK.value = 1;
    this.due = true;
  }
  // Only the director calls this (and scripts that compare pictures). Returns whether anything is different now
  set(o) {
    let same = true;
    for (const k of Object.keys(o))
      if (!alike(this.now[k], o[k])) {
        this.now[k] = o[k];
        same = false;
      }
    if (!same) this.apply();
    return !same;
  }
  apply() {
    if (!this.f) return;
    const n = this.now,
      floor = this.f.floor,
      m = (this.m = own(n, this.f, this.narrow)),
      u = A.uniformsOf(m, floor, n.room > 0.5);
    for (const k of Object.keys(u))
      if (U[k]) {
        const t = U[k];
        if (Array.isArray(u[k])) t.value.set(...u[k]);
        else t.value = u[k];
      }
    U.uNight.value = n.night;
    U.uPage.value.set(...this.page());
    U.uSlat.value.set(...n.slat);
    U.uSkirting.value = n.skirting;
    U.uGoods.value.set(m.back, m.mirror.times, m.mirror.from, m.mirror.to);
    U.uWallPaint.value.set(...m.wallPaint);
    U.uSunOn.value = m.sun.power > 0.001 ? 1 : 0;
    U.uDim.value = 1 - 0.8 * Math.max(0, m.late - m.lamp); // m.lamp is late * lamp: by day, and at night with the lamp on, this is exactly 1
    // the lamp over the shelf, and what the counter gives back of it
    const s = m.strip,
      g = m.given,
      aim = (a, b) => {
        const d = b.map((v, i) => v - a[i]),
          l = Math.hypot(...d);
        return d.map((v) => v / l);
      };
    U.uStripAt.value.set(...s.at, s.size[0] / 2);
    U.uStripAim.value.set(...aim(s.at, s.aim), 0);
    U.uStripLight.value.set(...s.colour).multiplyScalar((s.radiance * s.size[1]) / Math.PI);
    U.uTube.value = m.lamp;
    this.onLamp?.(m.lamp);
    U.uGivenAt.value.set(...g.at, 0);
    U.uGivenAim.value.set(...aim(g.at, g.aim), 0);
    U.uGivenLight.value.set(...g.colour).multiplyScalar((g.radiance * g.size[0] * g.size[1]) / Math.PI);
    U.uGivenSize.value.set(...g.size);
    // the telephone's screen
    U.uScreenLight.value.set(...(n.screen?.light ?? [0, 0, 0]));
    if (n.screen) n.screen.at.forEach((p, i) => U.uScreen.value[i].set(...p));
    // where the light that reaches a place came through the wall: two sums per place
    const W = A.LIGHT.window,
      map = (l, u, v) => {
        const [x, y, z] = l.way,
          [a, b] = l.at,
          [sw, sh] = W.sheet;
        u.value.set(-z / x / sw, 0, 1 / sw, ((z * W.x) / x - a) / sw + 0.5);
        v.value.set(-y / x / sh, 1 / sh, 0, ((y * W.x) / x - floor - b) / sh + 0.5);
        return x;
      };
    const px = PX / W.sheet[0];
    U.uSoft.value.set(((W.disc * Math.PI) / 180 / map(m.sun, U.uSunU, U.uSunV)) * 0.5 * px, (0.0314 / Math.max(0.05, map(m.car, U.uCarU, U.uCarV))) * 0.5 * px);
    this.due = true;
    this.version++;
  }
  // the page colour of this moment, 0..1: the very colour the page itself has, or one would see where the counter ends
  page() {
    const n = this.now,
      d = A.LIGHT.page;
    return (n.page ?? d.day.map((v, i) => v + (d.night[i] - v) * n.night)).map((v) => v / 255);
  }
  // the room for this moment: mixed on the graphics card (for what shines) and here (the sums)
  draw() {
    if (!this.due || !this.loaded) return false;
    this.due = false;
    const { dayTint, farTint, dayTop, windowTop, nightTop, max } = A.LIGHT.room,
      { sky, late, level } = this.m,
      top = [0, 1, 2].map((i) => dayTop[i] + sky[i] * windowTop),
      day = [0, 1, 2].map((i) => ((1 - late) * level[i]) / top[i]),
      dark = [0, 1, 2].map((i) => (late * level[i]) / nightTop[i]);
    const k = [dayTint.map((v, i) => v * day[i]), sky.map((v, i) => v * day[i]), farTint.map((v, i) => v * dark[i]), dark];
    this.mix.uK.value.forEach((v, i) => v.set(...k[i].map((c, e) => c * (i < 2 ? max[i] : i === 2 ? max[5] : max[2 + e]))));
    const { gl } = this;
    gl.setRenderTarget(this.mirror);
    gl.render(this.scene, this.camera);
    gl.setRenderTarget(this.gobo);
    gl.render(this.scene2, this.camera);
    gl.setRenderTarget(null);
    const low = this.low;
    U.uUnder.value.set(...[0, 1, 2].map((e) => low[0] * k[0][e] + low[1] * k[1][e] + low[5] * k[2][e] + low[2 + e] * dark[e]));
    const T = this.tables,
      half = THREE.DataUtils.toHalfFloat,
      h = this.half;
    for (let i = 0; i < ROUND * LEVELS * 2; i++)
      for (let e = 0; e < 3; e++)
        h[4 * i + e] = half(Math.min(60000, T[0][i] * k[0][e] + T[1][i] * k[1][e] + (late > 0 ? T[5][i] * k[2][e] + T[2 + e][i] * dark[e] : 0)));
    this.sky.needsUpdate = true;
    return true;
  }
  // how far every place of the window is from the nearest word (0..255 px): behind the words the counter stays the plain page colour. Two maps in one: red with the corner of the links (a box with a fifth number, wordBoxes), for
  // the soft shade of the day; green without it, for the night, where the lamp's light runs out towards that corner by itself (FALL)
  // soft: the light gives way within 0.3 s (words that have been scrolled there while one looks), otherwise at once
  quiet(words, w, h, soft = false) {
    const s = 6,
      far = 255,
      W = Math.ceil(w / s),
      H = Math.ceil(h / s),
      near = new Float32Array(W * H).fill(far * far),
      a = new Uint8Array(W * H * 2),
      cell = (v, max) => Math.min(max, Math.max(0, Math.floor(v / s)));
    for (const c of [1, 0]) {
      // green first, without the corner; then its box comes on top for red
      for (const [bx, by, bw, bh] of words.filter((b) => !b[4] === (c === 1)))
        for (let y = cell(by - far, H - 1), y1 = cell(by + bh + far, H - 1), x0 = cell(bx - far, W - 1), x1 = cell(bx + bw + far, W - 1); y <= y1; y++) {
          const Y = (y + 0.5) * s,
            dy = Math.max(by - Y, Y - by - bh, 0);
          for (let x = x0, i = (H - 1 - y) * W + x0; x <= x1; x++, i++) {
            const X = (x + 0.5) * s,
              dx = X < bx ? bx - X : X > bx + bw ? X - bx - bw : 0,
              d = dx * dx + dy * dy;
            if (d < near[i]) near[i] = d;
          }
        } // squares first, roots last, and only near each word: 33 ms before, 0.6 ms now
      for (let i = 0; i < near.length; i++) a[2 * i + c] = Math.sqrt(near[i]);
    }
    const old = U.uQuiet.value,
      gone = U.uQuietWas.value;
    if (gone !== FAR) gone.dispose();
    soft &&= old !== FAR && old.image.width === W && old.image.height === H;
    if (!soft && old !== FAR) old.dispose();
    U.uQuietWas.value = soft ? old : FAR;
    U.uQuietK.value = soft ? 0 : 1;
    this.since = performance.now();
    const t = new THREE.DataTexture(a, W, H, THREE.RGFormat);
    t.unpackAlignment = 1;
    t.minFilter = t.magFilter = THREE.LinearFilter;
    t.needsUpdate = true;
    U.uQuiet.value = t;
  }
  // the words are still taking their places (shop.js, Lights: until then more pictures are due)
  get yields() {
    return U.uQuietK.value < 1;
  }
  yield() {
    const k = Math.min(1, (performance.now() - this.since) / 300);
    U.uQuietK.value = k < 1 ? k * k * (3 - 2 * k) : 1;
    if (k < 1) return;
    U.uQuietWas.value.dispose();
    U.uQuietWas.value = FAR;
  }
}
// The boxes of the words that stand on the picture, in its own pixels. Words that are about to appear count as well: the window of the shop must not move when they do.
// In the lower right corner of the first screen and of What changed (on a computer) nothing changes with the words: there one box counts, always the same, that of the button that is always there. Its fifth number says so
export function wordBoxes(stage, first = true) {
  // first: on the first screen
  const st = stage.getBoundingClientRect(),
    // On a telephone the picture covers what has been scrolled up behind it: those words do not stand on it. (Counted, they took the light of the window off the wall as soon as the scrolling rested)
    holder = document.querySelector(".stage"),
    frame = getComputedStyle(holder).position === "sticky" ? holder.getBoundingClientRect() : null, // (on a computer it is as large as the window and lies under all words; in a very low window it goes away with the page)
    out = [],
    walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT),
    r = document.createRange();
  while (walk.nextNode()) {
    const n = walk.currentNode;
    if (!n.data.trim()) continue;
    const e = n.parentElement;
    if (
      e.closest(".announce,.hush,.skip,.cells,.tray-list,.do,.rehearsal,script,style") ||
      (!frame && e.closest(".tools,.then")) || // (see below)
      !e.checkVisibility() ||
      (!(first && e.closest(".hint,.hand,.reading")) && !e.checkVisibility({ opacityProperty: true, visibilityProperty: true }))
    )
      continue;
    r.selectNodeContents(n);
    const under = frame && !e.closest(".stage, .top, .then, .door, .closing") ? frame.bottom : -1e9;
    for (const q of r.getClientRects())
      if (q.width >= 2 && q.bottom > under && q.bottom >= st.top && q.top <= Math.min(innerHeight, st.bottom) && q.right >= 0 && q.left <= innerWidth)
        out.push([q.left - st.left, q.top - st.top, q.width, q.height]);
  }
  const b = !frame && first ? (document.querySelector(".box-step") ?? document.querySelector(".all-back")).getBoundingClientRect() : null;
  if (b?.width) out.push([b.left - st.left, b.top - st.top, b.width, b.height, 1]);
  return out;
}
