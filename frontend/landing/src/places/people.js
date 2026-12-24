// "People in the picture". Late afternoon, the shelf as the visitor has left it. Whoever comes down here sees the shopkeeper come, by the clock, not by the scroll: he
// slows down, looks down at the shelf and stands there, still, for as long as somebody reads. He never goes: on the way to the closing it is the view that leaves him behind (along). Whoever comes from below,
// from the form or loads the page again down here finds him standing there. From the first to the last moment his head is only squares of the picture; what draws him is person/person.js.
// The near wall has the colour of the page and the words stand on it, so nobody ever walks behind them.
import {
  BufferAttribute,
  BufferGeometry,
  Camera,
  DataTexture,
  DoubleSide,
  DynamicDrawUsage,
  GLSL3,
  Group,
  LinearFilter,
  LinearMipmapLinearFilter,
  Matrix4,
  Mesh,
  NearestFilter,
  NoColorSpace,
  PlaneGeometry,
  RawShaderMaterial,
  Scene,
  Sphere,
  Vector2,
  Vector3,
  Vector4,
  WebGLRenderTarget,
} from "three";
import { Place } from "./place.js";
import { loadPerson, passage, tileOf } from "../person/person.js";
import { CURVE, HEAD, PANE } from "../three/glsl.js";
import { U } from "../three/light.js";
import { LIGHT } from "../shop-light.js";
import { isNarrow } from "../views.js";
import { OVER } from "../how/over.js";
import * as R from "../film/rail.js";

// only the names he uses: the whole library handed over as one object could not be left out of the first screen's script any more (45 KB)
const THREE = {
  BufferAttribute,
  BufferGeometry,
  Camera,
  DataTexture,
  DoubleSide,
  DynamicDrawUsage,
  GLSL3,
  Group,
  LinearFilter,
  LinearMipmapLinearFilter,
  Matrix4,
  Mesh,
  NearestFilter,
  NoColorSpace,
  PlaneGeometry,
  RawShaderMaterial,
  Scene,
  Sphere,
  Vector2,
  Vector3,
  Vector4,
  WebGLRenderTarget,
};
// The window of the shop with its bars and the plant, as the back wall has it (materials.js): his light is asked for it point by point, so the bars lie on him as sharp as on the things round him and slide over him as he goes
const WINDOW = { glsl: PANE, uniforms: Object.fromEntries([..."uPane uShutter uSlats uSlat uCounter uWallOn uSunWay uSunPane uSunWall uCarWay uCarPane".split(" ")].map((n) => [n, U[n]])) };
const HOUR = 0.85, // the light on him was measured for this hour: it stands still here
  FADE = 420,
  REST = 300, // ms the page has to stand still before he comes
  FAR = 0.925, // 100 mm where he walks, in pixels, against 100 mm at the shelf
  PANEL = 0.78, // the upper edge of the shelf's back panel (y)
  SIDE = { wide: 0.6, narrow: 0.95 }, // 100 mm: so far he, or on a telephone the near wall, moves to the right while the view flies to his other side (along)
  root = document.documentElement;

// The near wall: a flat sheet in the colour of the page, close behind the counter, with a rounded edge. at: where it ends (x); z, round, deep: 100 mm. The edge is 15 pixels wide in the window 1536 x 816.
// With the same colour on both sides of the edge it was a grey post that grew out of a red lid. So the face grows a little darker towards its edge (turns: over so many units), and it keeps the light of the window
// from the wall far behind it: beside the edge that one lies in soft shade (shade: so wide). Where the shade begins depends on the eye, so the card works it out
const NEAR = { z: -2.1, round: 0.15, deep: 0.4, foot: -10.5, top: 40, turns: 2.5, shade: 2.6 },
  BACK = LIGHT.wallPane.z + 0.04;
export const wallEnd = (L) => -L.board.w / 2 - (L.narrow ? 0.55 : 0.6);
function buildNearWall(at, show) {
  const { z, round, deep, foot, top, turns, shade } = NEAR,
    // from far left along the face, round the edge, back along the side. The last number is how far round it is (0 the face, 1 the end of the side; 2 to 3: the shade on the wall behind)
    line = [[-90, z, 0], ...Array.from({ length: 9 }, (_, i) => (i * Math.PI) / 16).map((a) => [at - round + round * Math.sin(a), z - round + round * Math.cos(a), (0.62 * a * 2) / Math.PI]), [at, z - deep, 1]],
    P = [],
    T = [],
    I = [],
    strip = (list) =>
      list.forEach(([x, d, t], i) => {
        const n = T.length;
        P.push(x, foot, d, x, top, d);
        T.push(t, t);
        if (i) I.push(n - 2, n, n - 1, n - 1, n, n + 1);
      });
  strip([[0, BACK, 2], [0, BACK, 3]]);
  strip(line);
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(Float32Array.from(P), 3));
  g.setAttribute("aRound", new BufferAttribute(Float32Array.from(T), 1));
  g.setIndex(I);
  const m = new RawShaderMaterial({
    glslVersion: GLSL3,
    uniforms: { uPage: U.uPage, uNight: U.uNight, uShow: show },
    transparent: true,
    premultipliedAlpha: true,
    side: DoubleSide,
    vertexShader: `${HEAD} in vec3 position; in float aRound; uniform mat4 projectionMatrix, viewMatrix, modelMatrix; uniform vec3 cameraPosition; out float vRound, vHigh, vFar;
void main() { vec4 w = modelMatrix * vec4(position, 1.0); vRound = aRound;
  float at = ${at.toFixed(3)} + modelMatrix[3].x; if (aRound > 1.5) { vec3 e = cameraPosition; w.x = e.x + (at - e.x) * (e.z - w.z) / (e.z - ${(z - deep).toFixed(3)}) + (aRound - 2.0) * ${shade.toFixed(3)}; }
  vHigh = w.y; vFar = at - ${round.toFixed(3)} - w.x; gl_Position = projectionMatrix * viewMatrix * w; }`,
    // measured in Blender: by day the edge turns away from the window and grows darker, less so near the floor; at night it turns to the lamp
    fragmentShader: `${HEAD} in float vRound, vHigh, vFar; out vec4 color; uniform vec3 uPage; uniform float uNight, uShow; float grain(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))) - 0.5; }
void main() {
  if (vRound > 1.5) { float a = 1.0 - (vRound - 2.0); a = a * a * a * mix(0.13, 0.34, uNight) * uShow; color = vec4(0.0, 0.0, 0.0, a + grain(gl_FragCoord.xy) * step(0.002, a) / 255.0); return; }
  float t = vRound, k = ramp(0.0, 0.62, t), face = 1.0 - clamp(vFar / ${turns.toFixed(2)}, 0.0, 1.0); face *= face;
  vec3 day = vec3(-1.0) * (9.0 * face + mix(66.0 * k, 50.0, ramp(0.62, 1.0, t)) * mix(0.42, 1.0, ramp(-9.0, 8.0, vHigh))), night = vec3(16.0, 17.0, 22.0) * ramp(0.0, 1.0, t) + vec3(3.0, 3.4, 4.6) * face;
  color = vec4(uPage + (mix(day, night, uNight) + grain(gl_FragCoord.xy) * step(0.001, face)) / 255.0, 1.0) * uShow; }`,
  });
  const o = new Mesh(g, m);
  o.frustumCulled = false;
  o.renderOrder = 5; // after the wall and the floor of the shop, before the top of the counter
  return o;
}

export default class People extends Place {
  static id = "people";
  constructor(page) {
    super(page);
    this.el = document.querySelector(".people");
    this.clock = 0;
    this.there = false; // whoever comes here finds him standing there (enter, along); otherwise he walks in
    this.stage.over.push((gl, stage) => this.tiles(gl, stage));
  }
  // The near wall needs no file. Somebody who is here before the person's file has come finds the wall standing already
  raise() {
    const { world, layout } = this.shop;
    if (this.wall || !world) return;
    const show = { value: 0 };
    this.end = wallEnd(layout);
    this.wallOn = show;
    world.add((this.wall = buildNearWall(this.end, show)));
    this.page.furniture.add("nearWall", this.wall, show, [0, 0.22]); // it goes while the view has hardly begun to fly on, so that its edge never crosses behind the words
  }
  async build(kit, world) {
    this.raise();
    // the lightest step of quality takes the phone's file: fewer folds in motion, a smaller picture of the cloth
    const small = this.page.quality.name === "light" && !kit.narrow,
      pack = await (small ? new kit.constructor(kit.where, true) : kit).pack("person"),
      [bin, cloth] = await Promise.all([pack.file("nguoi"), pack.texture("nguoi-vai", { sharp: 4 })]),
      who = await loadPerson(THREE, { bin, cloth, curve: CURVE, night: U.uNight, lights: { lamp: U.uTube, level: U.uLevel, dim: U.uDim }, sun: WINDOW, behind: new Vector2(this.end, 0.36), fine: !small, turn: () => this.breathe() });
    await who.compile(this.stage.gl, this.stage.camera);
    if (this.shop.world !== world) return who.dispose();
    this.person = who;
    this.walk = passage(who);
    world.add((this.spot = new Group().add(who.group)));
  }
  // for the other places: who.here says whether somebody walks through the picture. Once he stands there he is a part of it like the shelf
  get who() {
    return this.walk?.state === "stands" ? null : this.person;
  }
  // the shelf is arranged anew: another file, another person
  drop() {
    this.there ||= this.walk?.state === "stands";
    if (!this.renewed) {
      this.person?.dispose();
      this.wall?.geometry.dispose();
      this.wall?.material.dispose();
    }
    this.renewed = false;
    this.person = this.walk = this.wall = null;
    U.uPersonAt.value.set(0, 0, 0, 0);
  }
  // The graphics were away: three.js brings everything of his to the card again by itself. What belonged to the old ones is only forgotten, never given back (the browser complains)
  renew() {
    this.renewed = true;
    this.person?.renew();
  }
  tryouts() {
    const { person } = this;
    return [
      // the sums once for real: the first time they take 13 ms, later one
      async () => {
        for (let i = 0; i < 12 && person === this.person && !this.here; i++) {
          person.at((i / 12) * person.duration);
          person.at(-1);
          await this.breathe();
        }
      },
      person.group,
      this.wall,
      // the small picture with the head and the tiles, over the picture as it is; not one tile is shown
      (stage) => {
        this.trying = true;
        stage.render();
        this.trying = false;
        stage.draw = true;
        stage.wake();
      },
    ];
  }

  // ---- where it is: from a little over half a window after the last step of "How it works" on, when the words come in from below
  measure() {
    const top = this.narrow ? this.page.holder.offsetHeight : 0,
      y = this.y(this.el),
      vh = this.high,
      pin = this.el.querySelector(".pin"),
      words = pin.querySelector(".step"),
      over = top + words.offsetTop + words.offsetHeight + 8 - vh;
    this.from = y - vh + OVER(this.narrow) * (top || vh);
    this.pinned = y - top;
    // words that are higher than the room under the picture (a low phone, larger letters) come into sight to their end only as the section leaves: the closing, where they fade, waits for that
    this.read = over > 0 && !root.classList.contains("flat") ? this.pinned + this.el.offsetHeight - pin.offsetHeight + over + 0.3 * vh : -Infinity;
    this.last = Math.max(this.pinned, y + this.el.offsetHeight - vh);
  }
  begins() {
    return this.from;
  }
  spots() {
    const at = (k) => this.pinned + (this.last - this.pinned) * k;
    return { in: at(0.3), out: at(0.95) };
  }
  // From the kitchen table into the shop: the photo on the telephone shows this very shelf. So one goes into that photo until its shelf lies on the real one, and there the pictures change; all others are a plain
  // cross-fade. To the closing and back it is the closing's own flight through the same shop, however fast somebody scrolls
  way(other, coming) {
    if (other === "closing") return null;
    // (also on a machine that cannot keep up with flights: it costs no more than the plain cross-fade. With less movement the director makes a short fade of it)
    const push = other === "how" && coming && this.intoPhoto(this.page.director.places.how);
    return push ? { by: "fade", ms: 600, push } : { by: "fade", ms: FADE };
  }
  // How the picture of the table has to grow and turn so that the shelf in its photo comes to lie on the shelf as it is seen from here. Both ends of the shelf in both pictures give one turn, one size and the point
  // that stays where it is
  intoPhoto(how) {
    const { M } = how,
      { stage, narrow } = this;
    if (!M?.page || !how.s || how.s.P < 2.98 || !this.views) return null; // only from the finished picture of the table
    const L = this.shop.layout,
      ends = [-1, 1].map((e) => [(e * L.board.w) / 2, 0, L.board.z + L.board.d / 2]),
      { photo } = M.page,
      table = R.overPhone(M, 1),
      there = ends.map((p) => {
        const q = R.project(M.shot, p, M.photo.h),
          [u, v] = R.unlens(q[0] / M.photo.w, q[1] / M.photo.h, M.photo.w / M.photo.h);
        return R.project(table, R.onPhone(M, photo.x + u * photo.w, photo.y + v * photo.h), M.H);
      }),
      here = ends.map((p) => R.project(this.views.people, p, stage.h)),
      a = [there[1][0] - there[0][0], there[1][1] - there[0][1]],
      b = [here[1][0] - here[0][0], here[1][1] - here[0][1]],
      n = a[0] * a[0] + a[1] * a[1],
      // b / a, as numbers with a direction: how much larger, how far turned
      k = [(b[0] * a[0] + b[1] * a[1]) / n, (b[1] * a[0] - b[0] * a[1]) / n],
      shift = [here[0][0] - (k[0] * there[0][0] - k[1] * there[0][1]), here[0][1] - (k[1] * there[0][0] + k[0] * there[0][1])],
      d = [1 - k[0], -k[1]],
      m = d[0] * d[0] + d[1] * d[1],
      at = [(shift[0] * d[0] + shift[1] * d[1]) / m, (shift[1] * d[0] - shift[0] * d[1]) / m],
      words = narrow ? 0 : this.el.querySelector(".step").getBoundingClientRect().right;
    return { at, zoom: Math.hypot(...k), turn: Math.atan2(k[1], k[0]), ms: 480, from: 0.65, to: 1, clear: narrow ? [0, 0] : [words + 6, words + 70] };
  }
  // From above he walks in, every time. From the form, or when the page is loaded down here, he stands there already; from below, too (along)
  enter(from, how) {
    this.raise();
    if (from !== "closing") this.there = from !== "how" && (from !== "shelf" || how?.by === "cut");
  }
  // (a cross-fade has him in its old picture already. In the flight to the closing he stays: along)
  leave(to) {
    if (to !== "closing") this.play(0, { here: false });
  }

  // ---- every picture
  step(dt, now) {
    if (!this.built || !this.walk) return false;
    const { director } = this.page,
      still = this.still(),
      come = !director.way && !this.stage.fade && director.goal === this;
    this.person.melt.w = this.spot.position.x = this.wall.position.x = 0;
    return this.play(dt, { here: still || come || this.there || this.person.here, there: this.there, rest: come && now - director.movedAt >= REST, still });
  }
  play(dt, how) {
    this.clock += dt * 1000;
    const what = !!this.walk && this.walk(this.clock, how);
    if (what === true) {
      this.stage.draw = true;
      this.shade();
    }
    return what !== false;
  }
  // The flight to the closing and back has the say of the closing. It asks here in every picture, k: how far it is (0..1), view: from where one looks; without them there is no flight, or it is over. He stands where he
  // stands, or goes on with his way, and the view leaves him behind. As long as the upper edge of the shelf's back panel is in the window he is there whole. Then what is left of him can be seen through the holes of that
  // panel only: it goes over into the colour of the page, and nobody is drawn any more. Whoever flies back up finds him from the same picture on; who has not come yet does not appear in the middle of the flight.
  // Returns how far he has been left behind, 0..1
  along(dt, k = 0, view = null) {
    const { board, narrow } = this.shop.layout,
      { person, walk } = this,
      left = view ? Math.min(1, Math.max(0, -R.project(view, [-board.w / 2, PANEL, board.z - board.d / 2], this.stage.h)[1] / (0.24 * view.s))) : 1;
    this.there ||= left === 1;
    if (!person) return left;
    // Seen from his other side his hand would come out beside the end of the shelf: he moves along a little. On a telephone the shelf is shorter and he stands half behind the near wall: there the wall does, until nothing is
    // to be seen between it and the shelf (it stays until he has gone: closing.js)
    this.spot.position.x = narrow ? 0 : SIDE.wide * k;
    this.wall.position.x = narrow ? SIDE.narrow * k : 0;
    person.melt.set(...U.uPage.value, left);
    this.play(dt, { here: left < 1 && (this.there || person.here), there: this.there, rest: false, still: walk.state === "still" });
    return left;
  }
  // no walking: less movement is asked for, or the lightest step of quality is still too slow (decided before he comes, never while he is there)
  still() {
    if (this.calm) return true;
    if (!this.person.here || this.walk.state === "still") this.slow = this.page.quality.name === "light" && this.page.director.slow >= 3;
    return this.slow;
  }
  // while he walks nothing else is made ready (rehearse.js, Quiet)
  progress() {
    return this.person?.here && this.walk.state === "comes" ? 0.5 : 1;
  }
  look() {
    // the tube of the lamp hangs just over the window here; on the phone and in low windows a sliver of it would lie behind "Log in". Its light stays
    return { view: this.views.people, light: { t: HOUR }, set: { counter: 1, lamp: 0, nearWall: 1 } };
  }
  // his shade on the wall behind (materials.js multiplies the wall by it)
  shade() {
    const { person } = this;
    U.uPerson.value = person?.here ? person.shade.texture : this.light.nowhere;
    if (person?.here) U.uPersonAt.value.copy(person.shade.at);
    else U.uPersonAt.value.set(0, 0, 0, 0);
  }
  // The head, after every picture and after each of the shifted ones at rest: always about 12 tiles, whatever number of pixels the page draws at this moment. They stand on the grid of the picture; while the view flies
  // past him the grid grows with the head and lies still on it, or the squares would flicker
  tiles(gl, stage) {
    const { person: who, trying } = this;
    if (!who || !(trying || who.here)) return;
    const dpr = gl.getPixelRatio(),
      { x, z } = who.group.position,
      [now, was] = [stage.view, this.views.people].map((v, i) => R.project(v, [x + (i ? 0 : this.spot.position.x), 6.5, z], stage.h)),
      k = now[2] / was[2];
    try {
      who.mosaic(gl, stage.scene, stage.camera, k * tileOf(this.views.people.s * dpr * FAR), {
        from: [0, 1].map((i) => (now[i] - k * was[i]) * dpr),
        ground: U.uPage.value.toArray(),
        unseen: !!trying,
        part: (...p) => U.uPart.value.set(...p), // where the words stand is a map of the window: the wall is plain near them, in the small picture as well
      });
    } finally {
      U.uPart.value.set(0, 0, 0, 0);
    }
  }
}
// Without a live shelf (no 3D, less data asked for): the picture in which he looks at the shelf, taken from this very page, the head already squares. Beside the words it takes the place of the
// still shelf for as long as this section is meant; on the phone it stands over the words and leaves with them
export function still() {
  if (document.querySelector(".passer")) return;
  const el = document.querySelector(".people"),
    pic = Object.assign(document.createElement("div"), { className: "passer" }),
    look = () => {
      const r = el.getBoundingClientRect(),
        host = isNarrow() ? el : document.querySelector(".stage");
      if (pic.parentElement !== host) host === el ? el.prepend(pic) : host.append(pic);
      root.classList.toggle("at-people", r.top < innerHeight * 0.48 && r.bottom > innerHeight * 0.55);
    };
  pic.setAttribute("aria-hidden", "true");
  el.classList.add("told"); // (css/people.css: now the section has its length)
  look();
  for (const n of ["scroll", "resize"]) addEventListener(n, look, { passive: true });
}
