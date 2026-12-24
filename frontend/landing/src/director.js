// Down the page: the places of one and the same shop, one after the other. The scroll (always the browser's own) says which one is meant; how one gets there is played by the clock,
// can be turned round at any moment and always ends in a finished picture. Exactly one place has the say over view, light, colours and furniture ("lead"); only this file writes them.
import { U, PLAIN, mixMoments } from "./three/light.js";
import { blendViews } from "./three/stage.js";
import { NOTHING, PARTS, Unborn } from "./places/place.js";
import { clamp, smooth, mix } from "./motion.js";

const FLIGHT = 700,
  FADE = 420,
  CALM = 180; // ms: a flight between two views, a cross-fade, the cross-fade for less movement
const HURRY = 320; // ms: a place that would be left again sooner than this, at the pace of the moment, is not begun at all
const same = (a, b) => a === b || (Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => v === b[i]));

export class Director {
  // page: what main.js has built; places: the list in the order of the page (places/index.js)
  constructor(page, places) {
    page.director = this;
    this.page = page;
    this.stage = page.stage;
    this.light = page.light;
    this.theme = page.theme;
    this.shop = page.shop;
    this.lead = this.goal = null;
    this.way = null;
    this.now = null;
    this.free = null;
    this.forced = null;
    this.yNow = -1;
    this.pace = 0;
    this.movedAt = -1e9;
    this.trail = [];
    this.slow = this.last = 0;
    this.arrivedAt = 0; // movedAt, arrivedAt: when the page was scrolled last, when this place got the say or a way ended (ms, clock of the pictures)
    this.button = document.querySelector(".button");
    this.again = document.querySelector(".login-again");
    this.defs = Object.fromEntries(places.map((d) => [d.id, { ...d }]));
    this.places = Object.fromEntries(places.map((d) => [d.id, d.place ? new d.place(page) : new Unborn(page, d)]));
    page.theme.ask = () => !!this.lead?.flip();
    page.route.hear.add(() => {
      this.dirty = true;
      if (!page.route.step) this.measure();
      this.stage.wake();
    });
  }
  get list() {
    return Object.values(this.places);
  }
  get story() {
    return this.list.filter((p) => p.id !== "door");
  } // those on the way of the scroll
  // The code of a place, once. When it is there the place is born; whoever waits for it goes there with the next picture
  fetch(id) {
    const d = this.defs[id];
    if (!d.load) return Promise.resolve();
    return (d.coming ??= d
      .load()
      .then((m) => {
        this.places[id] = new m.default(this.page);
        this.measure();
        this.dirty = true;
        this.stage.wake();
      })
      .catch((e) => {
        d.coming = null;
        console.warn(`${id}: ${e.message}`);
      }));
  }
  get place() {
    return this.goal?.id ?? null;
  } // where the scroll is
  get T() {
    return this.way ? this.way.T : (this.lead?.progress() ?? 1);
  } // how far the way there is, 0..1
  get moving() {
    return !!this.way || !!this.stage.fade || this.lead !== this.goal || this.T < 1;
  }

  // ---- where on the page each place begins
  measure(resized = false) {
    if (!this.page.views || this.page.route.step) {
      this.late ||= resized;
      return;
    }
    resized ||= this.late;
    this.late = false; // behind the door the sections have no place: afterwards
    for (const p of this.story) p.measure(resized);
    this.from = Object.fromEntries(this.story.map((p) => [p.id, p.begins()]));
    this.end = Math.max(1, document.documentElement.scrollHeight - innerHeight);
    this.low = this.button.getBoundingClientRect().bottom + scrollY; // where the orange button ends: asked here, not in every picture (the browser would lay the page out anew each time, 2 to 3 ms on a telephone)
    this.dirty = true;
  }
  placeAt(y) {
    let at = this.story[0];
    for (const p of this.story) if (y >= this.from[p.id] && this.from[p.id] >= this.from[at.id]) at = p;
    return at.id;
  }
  // The hour goes with the page: stops are [scrollY, t]. In steps, so that not every pixel of scrolling asks for new light
  hour(y, stops) {
    let t = stops[0][1];
    for (let i = 0; i + 1 < stops.length; i++) {
      const [a, u] = stops[i],
        [b, v] = stops[i + 1];
      if (y >= a) t = u + (v - u) * clamp((y - a) / Math.max(1, b - a));
    }
    const n = this.stage.every > 1 ? 60 : 400;
    return Math.round(t * n) / n;
  }

  // ---- off to another place
  head(to) {
    const from = this.lead,
      first = !from || this.first,
      had = this.goal;
    this.goal = to;
    this.first = this.early;
    this.early = false; // first: nobody has seen anything yet
    this.need(to);
    if (from === to) {
      this.way = null;
      to.enter(had?.id ?? null, null);
      return;
    } // turned round before the say had passed on
    const how = first ? { by: "cut" } : this.between(from, to);
    // it brings us there itself
    if (how.by === "own" && how.out && !this.plain) return from.depart(to.id);
    this.pass(from, to, how);
  }
  // Which way? Neighbours settle it between themselves, the one we leave first. Whoever jumps further (End, a link, the scroll bar) or comes out of the door gets a cross-fade straight to where he is
  between(from, to) {
    const i = this.story.indexOf(from),
      j = this.story.indexOf(to);
    if (from.id === "door" && this.page.route.cut) {
      this.page.route.cut = false;
      return { by: "cut" };
    }
    if (from.id === "door" || (i >= 0 && j >= 0 && Math.abs(i - j) > 1)) return { by: "fade" };
    const out = from.way(to.id, false);
    return out ? { ...out, out: true } : (to.way(from.id, true) ?? { by: "flight" });
  }
  // no flights: less movement is asked for (then every way is a short fade), or this machine cannot keep up with them (three pictures in a row over 36 ms during a flight; remembered for the visit)
  get plain() {
    return this.shop.calm || this.slow >= 3;
  }
  pass(from, to, how) {
    const { stage } = this,
      calm = this.shop.calm;
    if (calm && how.by !== "cut") how = { by: "fade", ms: CALM };
    else if (this.plain && how.by !== "cut" && how.by !== "fade") how = { by: "fade" };
    if (how.by === "fade" && !(calm && stage.weak)) this.melt(how); // (the old picture, before anybody tidies up)
    if (from) from.leave(to.id);
    else if (to.id !== "shelf") this.places.shelf.leave(to.id);
    this.way = how.by === "flight" ? { T: 0, ms: how.ms ?? FLIGHT, ease: how.ease ?? smooth, parts: how.parts ?? {}, start: this.now } : null;
    this.lead = to;
    this.arrivedAt = performance.now();
    to.enter(from?.id ?? null, how);
    this.onPlace?.(to.id);
  }

  // the picture of this moment fades away over whatever comes: between places, or inside one that has finished pictures only (less movement)
  melt({ ms = FADE, ride, push } = {}) {
    this.stage.melt(ms, ride, push);
    this.left = this.yNow;
    this.dye = this.theme.now;
  }

  // ---- every picture, first half: who has the say, what time is it there
  before(dt, now) {
    if (this.moving && !this.stage.fade && this.slow < 3 && !this.patient) this.slow = now - this.last > 36 ? this.slow + 1 : 0; // (patient: a script holds the clock for a film)
    this.last = now;
    const { route } = this.page;
    if (!this.page.views || (!this.from && !route.step)) return false;
    const y = route.step ? this.yNow : scrollY,
      was = this.yNow;
    this.moved = y !== was || this.dirty;
    this.dirty = false;
    this.yNow = y;
    // how fast the page is scrolled (px a second, over the last 120 ms). A jump (a link, the End key) is no pace: one goes there at once
    if (y !== was) {
      this.movedAt = now;
      this.trail.push([now, y]);
    }
    while (this.trail.length > 1 && now - this.trail[0][0] > 120) this.trail.shift();
    this.pace = now - this.movedAt > 70 || this.trail.length < 2 ? 0 : Math.abs(y - this.trail[0][1]) / Math.max(0.016, (now - this.trail[0][0]) / 1000);
    if (!this.off && !route.step && y > innerHeight * 0.1) this.ahead();
    let more = false,
      to = route.step ? this.places.door : this.places[this.placeAt(y)];
    if (to.unborn) {
      this.fetch(to.id);
      this.early = !this.goal;
      to = this.goal ?? this.places.shelf;
    } // its code is on the way: until then nothing changes
    if (to !== this.goal) {
      if (this.goal && this.hurry(to, y)) more = true;
      else this.head(to);
    } else if (this.lead !== this.goal && !this.lead.keeps(to.id)) {
      this.pass(this.lead, to, { by: "cut" });
    } // its own way is over: both looks are the same now
    const w = this.way;
    if (w) {
      w.T = Math.min(1, w.T + (dt * 1000) / w.ms);
      if (w.T >= 1) {
        this.way = null;
        this.arrivedAt = now;
      } else more = true;
    }
    const free = this.goal.id === "shelf" && this.T > 0.55;
    if (free !== this.free) {
      this.free = free;
      this.places.shelf.reach(free);
    }
    this.page.reader.paused = !free;
    return this.lead.step(dt, now) || more;
  }
  // Somebody flies past: the picture waits where it is and then goes straight to the place where the scroll slows down
  hurry(to, y) {
    if (to.id === "door" || this.pace < innerHeight * 1.5) return false;
    const i = this.story.indexOf(to),
      down = i > this.story.indexOf(this.goal),
      next = this.story[i + 1];
    const left = down ? (next ? this.from[next.id] - y : Infinity) : i > 0 ? y - this.from[to.id] : Infinity;
    return left / this.pace < HURRY / 1000;
  }
  // ---- second half, after the goods have moved: the look of this moment goes to the picture
  after(dt, now) {
    if (!this.lead) return false;
    const { stage } = this,
      w = this.way,
      goal = this.whole(this.lead.look(dt, now)),
      l = this.dyed(w ? this.blend(w, goal) : goal);
    if (stage.fade?.ride) stage.fade.moved = this.yNow - this.left;
    this.write(l);
    const more = this.lead.draw(dt, now);
    if (this.moved) this.header();
    return more;
  }
  // A cross-fade between places of different light (the closing's evening, the visitor's own day): the canvas is see-through where the page is plain, so the page's colour has to go along with the picture, or it would jump
  dyed(l) {
    const { stage, theme, dye } = this;
    if (!stage.fade) this.dye = null;
    if (!stage.fade || !dye) return l;
    const to = l.mood ?? { night: l.light.night, page: null, ink: l.light.night > 0.5 ? 1 : 0, rocker: !theme.dark },
      goal = to.page ?? theme.rgb(to.night);
    if (goal.every((v, i) => Math.abs(v - dye.page[i]) < 1.5)) return l;
    const k = smooth(stage.fade.t / stage.fade.time),
      page = goal.map((v, i) => mix(dye.page[i], v, k));
    return { ...l, mood: { ...to, night: mix(dye.night, to.night, k), page, ink: k < 0.5 ? dye.ink : to.ink }, light: { ...l.light, page } };
  }
  // everything a look has not said
  whole(l) {
    const night = l.mood?.night ?? this.theme.x,
      L = { ...PLAIN, ...l.light, night, page: l.mood?.page ?? null },
      set = { ...NOTHING, ...l.set };
    if (l.set && l.set.lamp === undefined) set.lamp = set.counter;
    return { view: l.view, light: L, mood: l.mood ? { night, page: null, ink: night > 0.5 ? 1 : 0, rocker: night < 0.5, ...l.mood } : null, set, scene: l.scene ?? null };
  }
  // between the look at the start of a flight and the one of the place: numbers side by side; the furniture at its own times
  blend({ T, ease, parts, start: a }, b) {
    const k = ease(T),
      on = (n) => {
        const [p, q] = parts[n] ?? PARTS[n] ?? [0, 1];
        return smooth((T - p) / (q - p));
      },
      num = (u, v) => (Array.isArray(u) && Array.isArray(v) ? u.map((x, i) => mix(x, v[i], k)) : typeof u === "number" && typeof v === "number" ? mix(u, v, k) : v);
    const light = Object.fromEntries(Object.keys(b.light).map((n) => [n, num(a.light[n], b.light[n])]));
    light.car = b.light.car;
    if (a.light.moment || b.light.moment || !same(a.light.sill, b.light.sill) || !same(a.light.wall, b.light.wall)) light.moment = mixMoments(a.light, b.light, k); // what single numbers cannot say: the sums themselves are mixed
    const page = a.mood?.page || b.mood?.page ? num(a.mood?.page ?? this.theme.rgb(a.light.night), b.mood?.page ?? this.theme.rgb(b.light.night)) : null,
      mood =
        a.mood || b.mood
          ? { night: light.night, page, ink: (k < 0.5 ? a : b).mood?.ink ?? (light.night > 0.5 ? 1 : 0), rocker: (b.mood ?? { rocker: !this.theme.dark }).rocker }
          : null;
    return {
      view: blendViews(a.view, b.view, k),
      light: { ...light, page },
      mood,
      set: Object.fromEntries(Object.keys(b.set).map((n) => [n, mix(a.set[n] ?? 0, b.set[n], on(n))])),
      scene: b.scene,
    };
  }
  // The one spot where view, light, colours and furniture are written
  write(l) {
    const { stage, light, theme } = this,
      was = this.now;
    if (this.forced) l = { ...l, light: { ...l.light, ...this.forced } };
    this.now = l;
    theme.wear(l.mood);
    const L = { ...l.light, room: l.set.counter > 0.5 ? 1 : 0 };
    if (L.night >= 0.86 && !L.moment && !this.forced) L.t = light.now.t; // in the dark the hour does not matter: no new light while one scrolls
    let other = light.set(L);
    if (this.page.furniture.show(l.set)) other = true;
    if (stage.show(l.scene)) other = true;
    stage.look(l.view);
    const v = l.view,
      key = [...v.t, v.yaw, v.pitch, v.s, v.cx, v.cy].map((n) => n.toFixed(3)).join();
    if (key !== this.seen) other = true;
    this.seen = key;
    if (!other) return;
    // without a graphics card: not while the page is scrolled, but as soon as it rests
    if (stage.weak && was && this.moved && !this.pausing) {
      clearTimeout(this.pause);
      this.pause = setTimeout(() => {
        this.dirty = this.pausing = true;
        this.seen = "";
        stage.wake();
      }, 160);
      return;
    }
    this.pausing = false;
    stage.draw = true;
  }
  // `Log in` in the corner is there while neither the orange button nor the large one at the end is
  header() {
    const { again, page, goal } = this;
    if (goal?.id === "closing" && document.activeElement === again) return; // never away from under the keyboard
    again.classList.toggle("on", !page.route.step && this.low - this.yNow <= 8 && goal?.id !== "closing");
  }

  // ---- packs, things, first drawings. Asked for at once when somebody is on the way there
  need(place) {
    const { shop, stage } = this,
      { kit, world } = shop;
    if (!kit) return Promise.resolve();
    if (place.world !== world) {
      if (place.world) place.drop();
      place.world = world;
      place.built = false;
      place.building = null;
    }
    return (place.building ??= (async () => {
      if (place.id !== "shelf") this.page.furniture.build().catch((e) => console.warn("the room:", e.message));
      const packs = await Promise.all(place.packs.map((n) => kit.pack(n)));
      if (shop.world !== world) return;
      await place.build(kit, world, ...packs);
      if (shop.world !== world) return;
      place.built = true;
      this.dirty = true;
      this.seen = "";
      stage.wake();
    })().catch((e) => {
      place.building = null;
      console.warn(`${place.id}: ${e.message}`);
    }));
  }
  // Somebody goes down before the quiet work has begun: what the places need is asked for now, side by side, so that he does not wait for one answer of the network after the other (0.3 s and more for each on a telephone line).
  // Nothing is made of it yet but the next place, and that in small pieces
  async ahead() {
    this.off = true;
    const { kit, world } = this.shop;
    for (const n of ["later", "kitchen", "person"]) kit.pack(n).catch(() => {});
    for (const { id } of this.story) {
      await this.fetch(id);
      if (this.shop.world !== world || this.stage.lost) return;
      if (id === "how" && !this.places.how.unborn) this.need(this.places.how);
      await new Promise((ok) => setTimeout(ok, 60));
    }
  }
  // The rest of the page is fetched, made and drawn once while nothing else happens, long before anybody gets there
  idle(quiet) {
    const { furniture } = this.page;
    quiet.add(() => furniture.build(), ...furniture.names.map((n) => () => this.tryOut(furniture.parts[n])));
    for (const id of Object.keys(this.places))
      quiet.add(
        () => this.fetch(id),
        async () => {
          const p = this.places[id];
          if (p.unborn) return;
          await this.need(p);
          if (p.built) quiet.first(...p.tryouts().map((t) => () => this.tryOut(t)));
        },
      );
  }
  // One thing is drawn once where nobody sees it: far above the shop, everything of it switched on. (The card prepares a material only when it draws it for the first time, and that takes up to 0.15 s.) A function tries itself out
  async tryOut(o) {
    const { stage } = this;
    if (!o || this.place !== "shelf" || stage.lost) return;
    if (typeof o === "function") {
      await o(stage);
      return;
    }
    const at = o.position.y,
      up = o.parent,
      all = [];
    if (!up) stage.scene.add(o);
    o.position.y = at + 900;
    o.traverse((c) => {
      all.push([c, c.visible, c.frustumCulled]);
      c.visible = true;
      c.frustumCulled = false;
    });
    stage.done = 0;
    stage.finish();
    stage.gl.render(stage.scene, stage.camera);
    for (const [c, v, f] of all) {
      c.visible = v;
      c.frustumCulled = f;
    }
    o.position.y = at;
    if (!up) o.removeFromParent();
    stage.draw = true;
    stage.wake();
  }

  // ---- the world changes
  attach() {
    this.page.furniture.attach();
    for (const p of this.list)
      if (p.world && p.world !== this.shop.world) {
        p.drop();
        p.world = null;
        p.built = false;
        p.building = null;
      }
    this.dirty = true;
    this.seen = "";
    if (this.goal && this.goal.id !== "shelf") this.need(this.goal);
  }
  redress() {
    this.page.furniture.redress();
    for (const p of this.list) if (p.built) p.redress(this.shop.kit);
    this.dirty = true;
    this.seen = "";
  }
  renew() {
    for (const p of this.list) if (p.built) p.renew();
    this.dirty = true;
    this.seen = "";
  }

  // ---- a picture from anywhere, under any light, into a picture of its own: what the shop's camera sees. The running picture is not touched.
  //      { view, w, h, ratio, light, set, hide: [things], target, rests }  -> a WebGLRenderTarget (its .texture; give it back as target next time). stage.sheet(target) makes a canvas of it
  photo({ light = {}, set = null, hide = [], ...o }) {
    const L = this.light,
      was = { ...L.now },
      quiet = [U.uQuiet.value, U.uQuietK.value],
      seen = hide.map((e) => e.visible),
      stood = this.page.furniture.shown;
    if (set) this.page.furniture.show({ ...NOTHING, ...set });
    L.set({ ...PLAIN, night: was.night, room: set?.counter > 0.5 ? 1 : 0, ...light });
    U.uQuiet.value = L.nowhere;
    U.uQuietK.value = 1;
    for (const e of hide) e.visible = false;
    this.stage.settle();
    const t = this.stage.picture(o);
    hide.forEach((e, i) => {
      e.visible = seen[i];
    });
    if (set) this.page.furniture.show(stood);
    [U.uQuiet.value, U.uQuietK.value] = quiet;
    L.set(was);
    this.stage.settle();
    return t;
  }
}
