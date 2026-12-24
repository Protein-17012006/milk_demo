// "How it works": behind the shoulder of the shop's camera, into its glass, the photo it takes and what the software counts in it, and that photo on a telephone on the kitchen table.
// One number P says where the picture is (0 the shelf, 1 the room, 2 the photo, 3 the telephone). The scroll sets where P has to go, a clock takes it there, and it can be turned round at any moment:
// film/rail.js has every view as a function of P, film/clock.js the clock. The pieces of the picture: how/lens.js, how/marks.js, how/kitchen.js.
import { Mesh, PlaneGeometry, RawShaderMaterial, Scene, GLSL3 } from "three";
import { OVER } from "../how/over.js";
import { Place } from "./place.js";
import * as R from "../film/rail.js";
import * as N from "../film/clock.js";
import { PLAIN, mixMoments } from "../three/light.js";
import { PRODUCTS } from "../products.js";
import { Lens } from "../how/lens.js";
import { Kitchen } from "../how/kitchen.js";
import { Counting } from "../how/marks.js";

const $ = (q) => document.querySelector(q),
  { smooth, part } = R,
  NOTHING = new Scene(), // the photo fills its frame: nothing of the shop is seen, so nothing of it is drawn
  LED = 1.6, // how bright the small light on the camera is when it blinks (furniture.js, led)
  AWAY = -9; // a mark far above the place: back to the shelf
const wallOf = ({ x, y, w, h }) => [x, y, w, h];
// The small pictures of the goods that the list beside the shelf has already loaded, for the list on the telephone
const pictures = async () => {
  const box = document.body.appendChild(Object.assign(document.createElement("div"), { hidden: true })),
    all = PRODUCTS.map(({ id }) => {
      const e = box.appendChild(Object.assign(document.createElement("i"), { className: "pic " + id })),
        im = new Image();
      im.src = /url\(["']?(.*?)["']?\)/.exec(getComputedStyle(e).backgroundImage)?.[1] ?? "";
      return [id, im];
    });
  box.remove();
  await Promise.all(all.map(([, im]) => im.decode().catch(() => {})));
  return Object.fromEntries(all.filter(([, im]) => im.naturalWidth));
};
// the light of the blinking lamp on the white rim round it: a soft spot that is only added
const makeSpill = () => {
  const o = new Mesh(
    new PlaneGeometry(1.5, 0.9),
    new RawShaderMaterial({
      glslVersion: GLSL3,
      transparent: true,
      premultipliedAlpha: true,
      depthTest: false,
      depthWrite: false,
      uniforms: { uStrong: { value: 0 } },
      vertexShader:
        "in vec3 position; in vec2 uv; uniform mat4 projectionMatrix, viewMatrix, modelMatrix; out vec2 vUv; void main() { vUv = uv - 0.5; gl_Position = projectionMatrix * (viewMatrix * modelMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(position.xy, 0.0, 0.0)); }",
      fragmentShader:
        "precision highp float; in vec2 vUv; uniform float uStrong; out vec4 color; void main() { vec2 p = vUv * vec2(1.5, 0.9) / vec2(0.18, 0.095); float r = dot(p, p); color = vec4(uStrong * (vec3(0.62, 0.23, 0.08) * exp(-r) + vec3(0.30, 0.14, 0.07) * exp(-r * 6.0)), 0.0); }",
    }),
  );
  o.frustumCulled = false;
  o.renderOrder = 13;
  o.visible = false;
  return o;
};

// Without a live shelf (no 3D, less data asked for): three finished pictures, taken from this very page with a full shelf, one for each step; they melt into each other where the steps change.
// The words and their lines do the same as beside the live picture. On a wide window they lie over the still shelf, on a phone, where that one leaves with the page, they stand over the words of this section
export function still() {
  const how = $(".how"),
    pin = how.querySelector(".pin"),
    lis = [...how.querySelectorAll(".step li")],
    stage = $(".stage"),
    narrow = matchMedia("(max-width: 760px), (max-width: 1000px) and (orientation: portrait)"),
    box = document.createElement("div");
  if (how.classList.contains("told")) return;
  box.className = "how-still";
  box.setAttribute("aria-hidden", "true");
  box.innerHTML = "<i></i><i></i><i></i>";
  how.classList.add("told");
  const put = () => (narrow.matches ? how.prepend(box) : stage.append(box)),
    way = () => {
      const r = how.getBoundingClientRect();
      return [r.top + scrollY, Math.max(3, r.height - pin.offsetHeight - (narrow.matches ? box.offsetHeight : 0)), innerHeight]; // (on a phone the picture stands in the section, over the words, and takes its height of it)
    },
    look = () => {
      const [first, long] = way(),
        at = N.marksOf(scrollY, first, long, innerHeight),
        gone = scrollY > first + long + OVER(false) * innerHeight; // then the next words have come in
      box.dataset.at = gone && !narrow.matches ? 0 : N.goal(at);
      lines(lis, at);
    };
  put();
  leads(lis, (m) => scrollTo({ top: N.placeOf(m, ...way()), behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" }));
  narrow.addEventListener("change", put);
  addEventListener("scroll", look, { passive: true });
  addEventListener("resize", look);
  look();
}
// The line under each step fills as its part of the way is walked; the step one is in stands in full ink
const lines = (lis, at) => {
  const now = R.clamp(Math.floor(at), 0, 2);
  lis.forEach((el, i) => {
    el.style.setProperty("--way", R.clamp(at - i).toFixed(3));
    el.classList.toggle("now", i === now);
  });
};

// The three steps look like something to choose from, so they are: each heading leads to its picture, by the same flight as scrolling there. to(m): scrolls to this mark of the rail
const PICTURES = { room: 0.5, photo: 1.85, table: 2.85 };
const leads = (lis, to) =>
  Object.entries(PICTURES).forEach(([name, mark], i) => {
    const h = lis[i].querySelector("h3"),
      a = h.querySelector("a") ?? document.createElement("a"); // (there already, when the live shelf has been given up for the finished pictures)
    if (!a.isConnected) {
      a.href = `#how-${name}`;
      a.append(...h.childNodes);
      h.append(a);
    }
    a.onclick = (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      to(mark);
    };
  });

export default class How extends Place {
  static id = "how";
  packs = ["kitchen"];
  constructor(page) {
    super(page);
    this.el = $(".how");
    this.pin = this.el.querySelector(".pin");
    this.words = this.el.querySelector(".step");
    this.lis = [...this.el.querySelectorAll(".step li")];
    this.lis[0].classList.add("now");
    leads(this.lis, (m) => scrollTo({ top: N.placeOf(m, this.first, this.long, this.free), behavior: this.calm ? "instant" : "smooth" }));
    this.holder = $(".stage");
    this.marks = new Counting(page.svg);
    this.lens = new Lens(this.stage);
    this.stage.over.push((gl) => {
      if (this.here) this.lens.draw(gl);
    });
    // the two programs of the lens are translated beside the page, and nobody flies into the glass before they are there: its first picture would wait for them (0.1 s on a telephone). At most two seconds: should the graphics be lost meanwhile, it goes on without
    const { gl, eye } = this.stage;
    this.clear = false;
    Promise.race([Promise.all([this.lens.glass.s, this.lens.veil.s].map((s) => gl.compileAsync(s, eye))), new Promise((ok) => setTimeout(ok, 2000))])
      .catch(() => {})
      .then(() => {
        this.clear = true;
        this.page.director.dirty = true;
        this.stage.wake();
      });
    this.ms = 0; // a clock of its own: the time that has really been shown
    this.sizes = 0;
    this.has = { photo: [], page: [] }; // for which state of the shelf each piece was made
    this.s = null;
  }

  // ---- where it is on the page
  measure(resized) {
    const vh = this.high,
      top = this.narrow ? this.holder.offsetHeight : 0,
      box = this.el.getBoundingClientRect();
    this.first = box.top + scrollY - top; // here the words stand still
    this.long = Math.max(3, box.height - this.pin.offsetHeight); // so far they stand
    this.free = vh - top; // the part of the window in which they stand
    this.H = top || vh;
    const { shelf, finder } = this.views,
      { stage } = this,
      column = this.narrow ? 0 : this.words.getBoundingClientRect().right,
      key = [stage.w, stage.h, this.narrow, column, ...Object.values(shelf).flat(), ...Object.values(finder)].map((v) => (typeof v === "number" ? v.toFixed(2) : v)).join();
    if (key === this.size) return;
    this.size = key;
    this.sizes++;
    // (on a telephone the canvas may be long at this moment, for the closing: the pictures here are always made for the height of this place)
    this.M = R.measure({ W: stage.w, H: this.narrow ? Math.min(stage.h, this.H) : stage.h, narrow: this.narrow, shelf, column, photo: finder, floor: this.shop.layout.floor });
    // another window in the middle of it: everything is there at once
    if (resized && this.here) this.arrive();
  }
  begins() {
    return this.first + N.MARKS.room * this.free;
  }
  // the kitchen stands still until the next words have come in from below; then the next place begins
  get end() {
    return this.first + this.long + OVER(this.narrow) * this.H;
  }
  spots() {
    const at = (m) => N.placeOf(m, this.first, this.long, this.free);
    return Object.fromEntries(Object.entries(PICTURES).map(([name, mark]) => [name, at(mark)]));
  }
  // how far one is, in steps. Nobody flies on to a picture whose things have not come yet
  mark(y) {
    this.room ||= !!this.page.furniture.parts.counter;
    const most = this.fresh || (this.room && this.built) ? 2.999 : this.room && this.clear ? 1.999 : 0.999;
    return Math.min(N.marksOf(y, this.first, this.long, this.free), most);
  }

  // ---- ways: to and from the shelf by itself; to "People" that place decides
  way(other) {
    return other === "shelf" ? { by: "own" } : null;
  }
  progress() {
    if (!this.s) return 1;
    return this.leaving ? 1 - Math.min(1, this.s.P) : this.s.done ? 1 : 0.5;
  }
  enter(from, how) {
    this.leaving = false;
    this.marks.come();
    this.empty();
    if (!how && this.clock) return; // turned round on the way out: the rail turns round with it
    this.clock = new N.Show(AWAY);
    if (from !== "shelf" || how.by !== "own") this.arrive();
  }
  // Somebody comes from further away, the page is opened in the middle, the window has changed: the picture of this mark, finished. Nothing is played, and nothing half finished is shown:
  // until every piece of it is there the page stays plain (fresh, plain; see step)
  arrive() {
    if (this.leaving) this.clock.settle(this.ms, AWAY);
    else this.fresh = true;
  }
  depart() {
    this.leaving = true;
  }
  keeps() {
    return this.leaving && this.s.P > 0;
  }
  leave() {
    this.marks.away(this.calm ? 180 : 300); // the picture melts into the next one, so what lies over it goes softly, too
    this.lens.aim(null, null);
    this.hang(0);
    this.lit(0.1);
    this.page.furniture.led(LED);
    this.shines = null; // (whoever comes back finds the light off between two blinks: it stayed on)
    this.clock = this.s = this.glass = null;
    this.leaving = this.fresh = this.plain = false;
  }
  // Whatever the visitor still held or had in the air when this place took off comes to rest in the first picture, and is counted
  empty() {
    const { shop, reader } = this,
      { hand } = shop;
    if (!hand.quiet) {
      hand.cancel();
      shop.settled();
    }
    if (!reader.last || String(reader.count()) !== String(reader.last)) {
      reader.touch();
      reader.settle();
    }
    this.stood = shop.model.units.map((u) => u.where[0] + u.lane + u.row).join("") + shop.model.covered;
  }

  // ---- things: the kitchen, the light on the rim of the camera
  async build(kit, world, pack) {
    this.pics ??= await pictures();
    await Promise.all([500, 600, 700].map((w) => document.fonts.load(`${w} 24px "Mona Sans"`)));
    const kitchen = new Kitchen(this.stage, this.lens);
    await kitchen.build(pack, { floor: this.shop.layout.floor, narrow: this.narrow }, () => this.breathe());
    const spill = makeSpill(),
      { gl, scene, camera } = this.stage;
    // The programs of all of it are translated beside the page (those of the lens already in the constructor). Otherwise the first picture of the kitchen waits for them (0.05 to 0.1 s), while somebody who is faster than the quiet work is flying there
    await Promise.all([gl.compileAsync(kitchen.scene, camera), gl.compileAsync(spill, camera, scene)]);
    this.kitchen = kitchen;
    this.spill = spill;
    world.add(spill);
  }
  drop() {
    // what was made before the graphics were lost belongs to nobody any more: giving it back is a message in the console
    if (!this.renewed) {
      for (const t of this.lens.photos) t?.dispose();
      this.kitchen?.dispose();
    }
    this.renewed = false;
    this.has = { photo: [], page: [] };
    this.lens.forget();
    this.kitchen = this.spill = this.half = null;
    this.room = false;
    if (this.clock) this.fresh = true;
  }
  renew() {
    this.renewed = true;
    this.has = { photo: [], page: [] };
    this.half = null;
    this.lens.forget();
    this.kitchen.forget();
    if (this.clock) this.fresh = true;
  }

  // ---- work that takes a while, one piece a picture: the photo, the places of the names, the outlines and the page of the telephone. While nothing moves; or, if somebody is faster, in the first pictures of
  // the flight that needs it, when the eye has hardly moved. Each piece: [the P whose picture needs it, what to do]
  pieces() {
    const { has, M, kitchen } = this,
      side = this.theme.dark ? 1 : 0,
      counts = this.reader.last,
      ratio = Math.min(this.narrow ? 3 : 2, this.stage.most),
      shelf = `${this.stood} ${counts} ${this.sizes}`,
      photo = `${shelf} ${ratio}`,
      page = `${counts} ${this.told}`,
      out = [];
    const need = (from, there, make) => {
      if (!there) out.push([from, make]);
    };
    need(2, has.photo[side] === photo, () => {
      this.take(side, ratio);
      has.photo[side] = photo;
    });
    need(2, has.names === shelf, () => {
      this.marks.arrange(M, this.shop.info, counts);
      has.names = shelf;
    });
    if (!kitchen) return out;
    need(3, has.lines === photo, () => {
      kitchen.draw(this.marks.finished, M.photo);
      has.lines = photo;
    });
    const what = { page: M.page, counts, when: this.told, pics: this.pics };
    need(3, has.page[side] === page || this.half?.key === page + side, () => {
      this.half?.bare.dispose();
      this.half = { key: page + side, bare: kitchen.paint(side, false, what) };
    });
    need(3, has.page[side] === page, () => {
      kitchen.page(side, { bare: this.half.bare, full: kitchen.paint(side, true, what) });
      this.half = null;
      has.page[side] = page;
    });
    return out;
  }
  // returns whether there is more to do
  work(s) {
    const { director, furniture } = this.page;
    if (!furniture.parts.counter || this.leaving || this.stage.lost) return false;
    // the sentence about the time of the reading is the one of the list; it is fixed when the telephone's page is painted, and stays while one sees it
    if (!this.told || s.P <= 2) this.told = director.places.shelf.text;
    const all = this.pieces(),
      rests = !s.busy && !this.theme.moving && performance.now() - director.movedAt > 90,
      next = rests ? all[0] : all.find(([from]) => from <= this.clock.rail.to);
    if (!next) return all.length > 0;
    next[1]();
    this.stage.draw = true;
    return true;
  }
  // What the shop's camera sees, under the light of the last reading: the room round the shelf as it is, without the camera itself
  take(side, ratio) {
    const { M } = this,
      L = N.lightOf(5),
      t = this.page.director.photo({
        view: M.shot,
        w: M.photo.w,
        h: M.photo.h,
        ratio,
        mips: true,
        target: this.lens.photos[side],
        light: { night: side, t: L.sun, sill: L.sill, wall: wallOf(L.wall), skirting: 0 },
        set: { counter: 1, cooler: 1, lamp: 0 },
        hide: this.spill ? [this.spill] : [],
      });
    this.lens.set(t, side);
  }
  // Everything that is new to the graphics card is drawn once before anybody comes: the photo, the telephone, the whole kitchen
  tryouts() {
    return [this.spill, () => this.rehearse()];
  }
  async rehearse() {
    const { stage, kitchen, page } = this,
      off = () => this.clock || this.kitchen !== kitchen || stage.lost || !page.furniture.parts.counter || !this.reader.last;
    if (off()) return;
    this.stood = this.shop.model.units.map((u) => u.where[0] + u.lane + u.row).join("") + this.shop.model.covered;
    this.told = page.director.places.shelf.text;
    for (let i = 0; i < 9 && !off() && this.pieces().length; i++) {
      this.pieces()[0][1]();
      await this.breathe();
    }
    if (off()) return;
    // the kitchen itself, far above its place, and the lens beside the window; then the shop again, in the same moment
    const { gl } = stage,
      was = stage.other;
    kitchen.group.position.y += 900;
    kitchen.set(this.M, 0.5, 0);
    this.lens.aim({ x: -99, y: -99, w: 9, h: 9, dome: [-99, -99], R: 1, bend: 0, light: 1, round: 0, solid: 1, edge: 1 }, { stay: 1 });
    stage.other = kitchen.scene;
    stage.done = 0;
    stage.finish();
    gl.render(kitchen.scene, stage.camera);
    this.lens.draw(gl);
    stage.other = was;
    kitchen.group.position.y -= 900;
    this.lens.aim(null, null);
    stage.render();
    stage.draw = true;
    stage.wake();
  }

  // ---- every picture
  step(dt) {
    const { director } = this.page;
    this.ms += dt * 1000;
    const at = this.leaving ? AWAY : this.mark(director.yNow);
    if (this.fresh) this.clock.settle(this.ms, at);
    else if (director.plain && !this.leaving) this.leap(at);
    this.clock.counting = (this.marks.planEnd ?? 3000) + 450; // so long it takes to count this shelf
    this.s = this.clock.step(this.ms, at);
    if (this.calm) Object.assign(this.s, { corners: this.s.P <= 1 ? 1 : 0, arms: 1, out: 0, led: 1 });
    const more = this.work(this.s);
    if (this.fresh) {
      const to = this.clock.rail.to,
        whole = this.room && (to < 2 || this.clear) && (to < 3 || this.built) && !this.pieces().some(([from]) => from <= to);
      if (whole && this.plain) this.stage.melt(this.calm ? 180 : 420);
      this.plain = !whole;
      this.fresh = !whole;
      return more || whole;
    }
    return more || this.s.busy;
  }
  // No flights: less movement is asked for, or this machine cannot keep up. Then the pictures melt into each other; for less movement everything is counted already
  leap(at) {
    const to = N.goal(at),
      was = this.clock.rail.to;
    if (to === was) return;
    this.marks.away(this.calm ? 180 : 420, true);
    this.stage.melt(this.calm ? 180 : 420);
    this.clock.settle(this.ms, at);
    if (this.calm) return;
    if (to === 2 && was < 2) this.clock.came = this.ms;
    if (to === 3) this.clock.there = this.ms;
  }
  look() {
    const { s, M } = this,
      { P } = s,
      { places, yNow } = this.page.director;
    // the window's light stands still for less movement and on weak machines
    const sun = this.calm || this.page.quality.name === "light" ? N.lightOf(2) : { sun: s.hour, sill: s.sill, wall: s.wall },
      own = { t: sun.sun, sill: sun.sill, wall: wallOf(sun.wall), skirting: 0 };
    own.wall[0] -= 1.1 * this.theme.x; // at night weak light runs out in a wide ring round the words (materials.js), so the patch keeps a little further away from Log in
    if (this.plain) {
      this.glass = null;
      return { view: M.room, scene: NOTHING, light: own, set: { counter: 1, camera: 1, cooler: 1, lamp: 0 } };
    }
    if (P > 2) return { view: R.overPhone(M, P - 2), scene: this.kitchen.scene, light: own, set: { counter: 1, camera: 1, cooler: 1, lamp: 0 } };
    if (P >= 1) {
      this.glass = P > 1 ? R.inGlass(M, P - 1) : null;
      return { view: P > 1 ? R.intoGlass(M, P - 1) : M.room, scene: this.glass?.alone > 0.998 ? NOTHING : null, light: own, set: { counter: 1, camera: 1, cooler: 1, lamp: 0 } };
    }
    // a step back: from the light of the shelf to the light of the room the sums themselves are mixed (light.js)
    this.glass = null;
    this.back = R.stepBack(M, P);
    const { view, room } = this.back,
      k = smooth(part(P, 0, 0.9)),
      night = this.theme.x,
      from = { ...PLAIN, night, t: places.shelf.hour(yNow) };
    return {
      view,
      light: k > 0 ? { t: from.t, skirting: 0, moment: mixMoments(from, { ...PLAIN, night, ...own }, k) } : { t: from.t },
      set: { counter: room, camera: P > 0 ? 1 : 0, cooler: room, lamp: 0 },
    };
  }
  draw() {
    const { s, M, glass } = this,
      { P } = s;
    if (s.at !== this.lined) lines(this.lis, (this.lined = s.at));
    if (this.plain) {
      this.lens.aim(null, null);
      this.marks.clear();
      return false;
    }
    this.hang(P < 1 ? this.back.lift : 0);
    this.lit(s.led);
    if (glass) this.lens.aim(P > 1.2 ? { ...glass, solid: smooth(part(glass.open, 0.02, 0.5)) } : null, { stay: 1 - glass.alone, ...R.edges(M, P) });
    else this.lens.aim(null, null);
    let onto = null;
    if (P > 2) {
      this.glass = null;
      if (this.kitchen.set(M, P - 2, s.land)) this.stage.draw = true;
      const v = R.overPhone(M, P - 2);
      onto = (x, y) => R.project(v, R.onPhone(M, x, y), M.H);
      onto.number = (i) => this.kitchen.number(M, i);
    }
    this.marks.draw(s, this.glass, onto);
    return false;
  }
  // the camera on its pole: how much higher than its place it hangs; its small light, 0.1 (off) to 1
  hang(up) {
    if (up === this.hangs || !this.page.furniture.parts.camera) return;
    this.hangs = up;
    this.page.furniture.lift(up);
    this.place();
  }
  lit(v) {
    if (v === this.shines) return;
    this.shines = v;
    this.page.furniture.led(LED * v);
    if (!this.spill) return;
    this.spill.material.uniforms.uStrong.value = v - 0.1;
    this.spill.visible = v > 0.104;
    this.place();
  }
  place() {
    const c = this.page.furniture.parts.camera,
      a = (24 * Math.PI) / 180;
    if (c && this.spill) this.spill.position.set(c.position.x + 0.815 * Math.sin(a), c.position.y + 0.064, c.position.z + 0.815 * Math.cos(a));
  }
}
