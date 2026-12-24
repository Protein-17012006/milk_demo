// The closing: the visitor's own hand pulls the shutter down, the evening comes, the last light is the telephone beside the shelf, and there stands `Log in`.
// What happens when is evening/evening.js, its light evening/light.js; here it is brought to the page: where the scroll is, the way from and to "People", the words.
import { Place } from "./place.js";
import { blendViews } from "../three/stage.js";
import { Closing as Rhythm, END, FLY, FLY_AT, PAUSE, SHUT_FROM, doorView, inks, pageAt, smooth } from "../evening/evening.js";
import { SLAT, doorMoment } from "../evening/light.js";
import { Telephone } from "../telephone.js";
import { Tall } from "../tall.js";
import { clamp } from "../motion.js";

const RAD = Math.PI / 180,
  QUICK = 0.2; // s: what belongs to "People" alone is gone so soon after the take-off, and the telephone is there
const rgb = (c) => `rgb(${c.join(" ")})`;
// a view of evening.js in the numbers of the page: the lens for a picture of this height
export const lens = ({ far, ...v }, h) => ({ ...v, fov: (2 * Math.atan(h / 2 / (v.s * far))) / RAD });

// The name of the page once more: this picture is the one that people show each other. The same link as in the head, at the same place in the window, there while the frame stands round `Log in` (css/closing.css);
// it is the last stop of the Tab key, from the end of the page back to its beginning
const named = (el) => {
  if (!el.querySelector(".brand")) el.querySelector(".last").append(document.querySelector(".top .brand").cloneNode(true));
};

export default class Closing extends Place {
  static id = "closing";
  constructor(page) {
    super(page);
    this.root = document.documentElement;
    this.el = document.querySelector(".closing");
    named(this.el);
    this.pin = this.el.querySelector(".pin");
    this.last = this.el.querySelector(".last");
    this.big = this.el.querySelector(".big");
    this.words = [this.el.querySelector("h2"), this.big.firstElementChild, ...this.el.querySelectorAll(".way-in > *")];
    this.c = new Rhythm();
    this.tele = Telephone.of(page);
    this.tall = Tall.of(page);
    this.grown = 0; // on a telephone: how far the lower part of the picture is there
    this.inked = null;
    this.left = 1;
  }
  build(kit, world) {
    return this.tele.build(world);
  }
  // Drawn once unseen: the telephone, and what the browser itself draws here for the first time: letters with an edge of two colours, the frame that closes, the box that opens, the button on its way. One after the other:
  // each of them holds the page for a moment, and nobody shall notice that either
  tryouts() {
    const show = (html) => async () => {
      const e = document.createElement("div");
      e.className = "rehearsal evening";
      e.inert = true;
      e.setAttribute("aria-hidden", "true");
      e.innerHTML = html;
      document.body.append(e);
      await new Promise((ok) => setTimeout(ok, 220));
      e.remove();
    };
    return [
      this.tele.group,
      show('<i class="big"><span>Log in</span></i>'),
      show('<i class="big"><span style="background: linear-gradient(var(--page) 40%, var(--page) 40%) text; color: transparent">Log in</span></i>'),
      show('<i class="big on"><span>Log in</span></i>'),
      show('<i class="carry" style="left: 0; top: 120px; width: 90px; height: 40px"></i>'),
    ];
  }
  redress() {
    this.tele.redress();
  }
  renew() {
    this.tele.renew();
  }

  // ---- where it is. Its words stand still from "pinned" on; what is left of the page from there, however long the browser's own bars make it, is the way of the shutter
  measure() {
    const top = this.y(this.el),
      frame = this.narrow ? parseFloat(getComputedStyle(this.pin).top) || 0 : 0;
    this.H = frame + this.pin.offsetHeight; // the height the words have been laid out for: on a telephone the window may be higher than that once its bars are gone
    this.end = Math.max(1, document.documentElement.scrollHeight - innerHeight);
    const { people } = this.page.director.places;
    this.pinned = Math.min(top - frame, this.end - 0.5 * this.high); // (a very low window pins nothing: there it is the last half window of the page)
    // Where the flight begins: a good half of a window before that. On a telephone the words of "People" stand under the picture and fade with it: there it waits until the sentence and the top of `Log in` have come in behind them
    const [h2] = this.words,
      off = this.narrow ? top + h2.offsetTop + h2.offsetHeight + 40 - this.high : this.pinned + FLY_AT * this.high;
    this.from = Math.min(this.pinned, Math.max(off, people.begins() + 8, people.read ?? -Infinity));
    // behind the words of a telephone the picture is plain over the whole width
    this.plain = this.narrow ? Math.round(this.H - (this.last.offsetHeight + parseFloat(getComputedStyle(this.pin).paddingBottom)) - 8) : Infinity;
    if (this.narrow) this.root.style.setProperty("--plain", this.plain + "px");
  }
  begins() {
    return this.from;
  }
  spots() {
    return { pinned: this.pinned, dusk: this.pinned + (this.end - this.pinned) * 0.6, end: this.end };
  }
  q(y = this.page.director.yNow) {
    return y < this.pinned ? (y - this.pinned) / innerHeight : (END * Math.min(1, (y - this.pinned) / Math.max(1, this.end - this.pinned)));
  }

  // ---- ways. To and from "People" by itself: the shopkeeper stands there, and the view leaves him behind (people.js, along)
  way(other) {
    if (other === "door") {
      const how = this.page.director.places.door.way("closing", true); // the door knows. But whoever presses `Log in` while the shopkeeper is still in the picture gets a cross-fade: he never goes from one picture to the next
      return this.left < 1 ? { by: "fade" } : how;
    }
    if (other !== "people") return { by: "fade" };
    return { by: "own" };
  }
  progress() {
    return this.c.T;
  }
  keeps() {
    return this.c.T > 0;
  }
  enter(from, how) {
    const q = this.q();
    this.tele.hold(true);
    // from "People" the evening is walked into; whoever jumps here sees it come from its beginning; whoever comes back or reloads finds it as it was
    if (how && how.by !== "own") this.c.finish(from && from !== "door" ? Math.min(q, SHUT_FROM) : q, this.now);
    else if (how) {
      this.left = 0; // (the lamp may not even blink in the first picture)
      Object.assign(this.c, { pale: this.theme.x > 0.5, ink: this.theme.x > 0.5 ? 1 : 0 }); // at night the words are pale already when the flight begins (they went dark for a moment, and pale again from above)
    }
    if (how) this.grown = how.by === "cut" ? 1 : 0;
    this.style();
    if (from === "door") for (const a of this.el.querySelector(".brand").getAnimations()) a.finish(); // the name stood over the form, too: it is simply still there
  }
  leave(to) {
    if (to !== "people") this.page.director.places.people.along?.(0); // (somebody has left in the middle of the flight: he is in the old picture only)
    this.tele.hold(false);
    this.c.rest();
    for (const e of this.words) e.style.cssText = "";
    this.big.classList.remove("on");
    this.root.classList.remove("dusk", "tall");
    this.stage.canvas.style.removeProperty("--grown");
    if (this.people) this.people.style.opacity = "";
    this.faded = 1;
    this.tall.release();
    this.el.style.removeProperty("--ink");
    this.name("Daylight");
    this.inked = null;
  }

  // ---- every picture
  get now() {
    const { theme, page } = this;
    return { night: theme.x, dark: theme.dark, calm: this.calm, rough: page.quality.name === "light" };
  }
  step(dt) {
    const { c } = this;
    if (this.calm && c.T === 1 && c.turns(this.q(), dt)) this.page.director.melt({ ms: PAUSE * 1000 }); // less movement: the evening comes in finished pictures
    // (however fast somebody scrolls: the hand pulls the shutter, and the lamp goes out, when the view has left the shopkeeper behind)
    const more = c.step(dt, this.left < 1 ? Math.min(this.q(), SHUT_FROM) : this.q(), { ...this.now, here: this.page.director.goal === this }),
      high = this.narrow && this.tall.can;
    this.root.classList.toggle("tall", high); // (the window can become another one while one is here)
    if (high) return this.stretch(dt) || more;
    if (this.faded < 1) {
      this.people.style.opacity = "";
      this.faded = 1;
    }
    return more;
  }
  // On a telephone the picture grows over the whole window while the view flies here; "People" makes room for it. After a cross-fade it grows on its own
  stretch(dt) {
    const { c } = this,
      long = this.tall.grow(),
      was = this.grown;
    this.grown = c.T < 1 ? smooth((c.T - 0.15) / 0.6) : long ? (this.calm ? 1 : Math.min(1, was + dt / 0.3)) : 0;
    if (was !== this.grown) this.stage.canvas.style.setProperty("--grown", this.grown.toFixed(3));
    this.people ??= document.querySelector(".people .step");
    const full = this.faded ?? 1,
      goal = clamp(1 - (c.T * FLY) / 0.25),
      o = Math.max(goal, full - dt / 0.25); // (after a cross-fade the clock of the flight stands at its end already: the words still take their time)
    if (o !== full) this.people.style.opacity = o < 1 ? o.toFixed(2) : "";
    this.faded = o;
    return !long || (this.grown > 0 && this.grown < 1) || o !== goal;
  }
  look(dt, now) {
    const { c, stage } = this,
      { people } = this.page.director.places,
      mine = lens(doorView(stage.w, this.H, this.narrow, this.plain), stage.h),
      flying = c.T < 1,
      there = flying ? people.look(0, now) : null, // what is still, or again, that of "People": its view, its furniture
      gone = clamp(1 - (c.T * FLY) / QUICK),
      view = flying ? blendViews(there.view, mine, c.view) : mine,
      left = (this.left = (flying ? people.along?.(dt, c.view, view) : people.along?.(0)) ?? 1), // how far the view has left the shopkeeper behind
      set = { telephone: 1 };
    if (flying) {
      for (const [n, v] of Object.entries(there.set ?? {})) set[n] = v * gone;
      set.counter = (there.set?.counter ?? 0) * (1 - smooth((c.T - 0.2) / 0.65));
      set.telephone = 1 - gone;
      if (this.narrow) set.nearWall = set.counter = 1 - left; // beside the short shelf one would see where his clothes end: the wall he stands behind (no words stand on it here) and the counter stay until he is out of the picture
    }
    const { room, keep, sun, shutter, lamp, street, car, beam } = c,
      // the passing car: its light swells and fades. As it was (a sine to the power of 0.7) it stood there and went out within one picture, and with it a seventh of the window
      swell = car < 0 ? 0 : smooth(Math.min(car, 1 - car) / 0.14),
      at = { room, keep, sun, shutter, lamp, street, car, beam: beam * swell, view: c.view, page: c.page };
    return {
      view,
      light: {
        t: sun,
        shutter,
        slats: 1,
        slat: SLAT,
        lamp,
        street,
        car,
        screen: this.tele.lamp(set.telephone),
        moment: { key: Object.values(at).join(), make: (A, n, fit, narrow) => doorMoment(A, at, fit, narrow) },
      },
      mood: { night: room, page: c.page, ink: c.pale ? 1 : 0, rocker: c.rocker },
      set,
    };
  }
  draw() {
    this.style();
    return false;
  }
  // The words. They turn from dark to pale as the edge of the shutter's shade runs down over them: every part of a letter is always one or the other
  style() {
    const { c } = this,
      light = this.calm ? this.theme.now.ink > 0 : c.pale, // less movement: while one picture melts into the next the words turn half way, with the page
      key = `${c.ink} ${c.page} ${c.frame > 0} ${c.mine} ${light}`;
    if (key === this.inked) return;
    this.inked = key;
    const [dark, pale] = inks(c.room).map(rgb),
      turning = c.ink > 0 && c.ink < 1;
    this.el.style.setProperty("--ink", light ? pale : dark);
    if (turning) {
      const r = this.words.map((e) => e.getBoundingClientRect()),
        top = Math.min(...r.map((b) => b.top)),
        y = top + (Math.max(...r.map((b) => b.bottom)) - top) * c.ink;
      this.words.forEach((e, i) => {
        const p = (((y - r[i].top) / Math.max(1, r[i].height)) * 100).toFixed(1);
        e.style.cssText = `background: linear-gradient(${pale} ${p}%, ${dark} ${p}%) text; color: transparent`;
      });
    } else if (this.turned) for (const e of this.words) e.style.cssText = "";
    this.turned = turning;
    this.big.classList.toggle("on", c.frame > 0);
    this.root.classList.toggle("dusk", c.room > 0.06 && c.room < 0.94);
    this.name(c.mine ? "Shelf lamp" : "Daylight");
  }
  // what the switch in the corner is, for those who hear the page
  name(is) {
    const b = this.theme.button;
    if (b.getAttribute("aria-label") === is) return;
    b.setAttribute("aria-label", is);
    b.title = is;
  }
  flip() {
    return this.c.flip();
  }
}

// Without a live shelf (css/closing.css): three pictures that melt into each other as one scrolls: the last sun, the blue hour, the dark with the telephone. By night only the last one
export function still({ theme }) {
  const $ = (q) => document.querySelector(q),
    root = document.documentElement,
    el = $(".closing"),
    pin = el.querySelector(".pin"),
    box = document.createElement("div"),
    NARROW = matchMedia("(max-width: 760px), (max-width: 1000px) and (orientation: portrait)"),
    ROOM = [0, 0.52, 1];
  if ($(".evenings")) return;
  named(el);
  box.className = "evenings";
  box.setAttribute("aria-hidden", "true");
  box.innerHTML = "<i></i><i></i><i></i>";
  let was;
  const wear = (at) => theme.wear(at && !theme.dark ? { night: ROOM[at], page: pageAt(ROOM[at]), ink: 1, rocker: at < 2 } : null);
  const look = () => {
    const host = NARROW.matches ? pin : $(".stage"), // a telephone's picture stands in the page and has gone by then: these stand behind the words
      top = el.getBoundingClientRect().top,
      end = root.scrollHeight - innerHeight,
      pinned = scrollY + top,
      q = top > 0 ? -top / innerHeight : (scrollY - pinned) / Math.max(1, end - pinned),
      at = q < FLY_AT ? null : theme.dark ? 2 : q < 0.3 ? 0 : q < 0.75 ? 1 : 2;
    if (box.parentElement !== host) host === pin ? host.prepend(box) : host.append(box);
    box.classList.toggle("soon", top < innerHeight * 2);
    if (at === was) return;
    was = at;
    if (at === null) delete box.dataset.at;
    else box.dataset.at = at;
    wear(at);
    el.style.setProperty("--ink", at === null ? "" : rgb(inks(theme.dark ? 1 : ROOM[at])[at ? 1 : 0]));
    el.querySelector(".big").classList.toggle("on", at === 2);
    root.classList.toggle("dusk", at === 1);
  };
  for (const n of ["scroll", "resize"]) addEventListener(n, look, { passive: true });
  const move = theme.onMove;
  theme.onMove = () => {
    move();
    was = undefined;
    look();
  };
  look();
}
