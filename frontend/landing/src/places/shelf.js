// The first screen and "What changed": the shelf close by, for the hands. The reading, the list, the hints, the log with its photos hang together here; the opening is played here, too.
import { Place } from "./place.js";
import { WITH_BOX } from "../config.mjs";
import { Hands } from "../hands.js";
import { PRODUCTS } from "../products.js";
import { Arrival, TIMES } from "../arrive.js";
import * as W from "../words.js";

const $ = (q) => document.querySelector(q);
const differ = (a, b) => a.map((v, k) => k).filter((k) => a[k] !== b[k]),
  NAMES = PRODUCTS.map((p) => p.name);

export class Shelf extends Place {
  static id = "shelf";
  constructor(page) {
    super(page);
    this.root = document.documentElement;
    this.holder = $(".stage");
    this.section = $("#changed");
    this.reading = $(".reading");
    this.strip = $(".strip");
    this.when = $(".reading .when");
    this.line = $(".when-text");
    this.hint = $(".hint");
    this.see = $(".see");
    this.log = null; // "What changed": slot, photos, wall (../changes.js). Fetched by photos()
    this.list = this.reader.list;
    this.readAt = 0;
    this.boxed = !WITH_BOX; // has the box been touched? Then nobody is invited to it any more
    this.text = W.lastReading();
    this.news = null;
    this.top = 1;
    setInterval(() => this.age(), 10000);
    this.listen();
  }

  // ---- the shelf is filled: at the start, and again when the window changes between the two arrangements. Called by main.js before the first look
  fill(narrow) {
    this.reader.fresh();
    this.list.clear();
    this.log?.clear();
    this.missed = null;
    this.openedHere ??= scrollY > innerHeight * 0.3; // the page was opened (again) further down: there everything hangs already, nothing is played
    this.boxed = !WITH_BOX;
    clearTimeout(this.next);
    this.news = null;
    this.readAt = 0;
    this.when.classList.remove("old");
    this.root.classList.remove("read");
    this.see.hidden = true;
    this.hands?.attach();
    // on a phone the line about the reading and the invitation stand between the shelf and its numbers
    narrow ? this.strip.prepend(this.when) : this.reading.querySelector("h2").after(this.when); // (after the heading nobody sees: whoever goes from heading to heading finds it there)
    (narrow ? this.strip : this.holder).prepend(this.hint);
    this.hands ??= new Hands(this.shop, this.holder);
    this.hands.say = this.page.say;
    this.hands.invite(false);
  }
  measure(resized) {
    this.top = Math.max(1, this.y(this.section) - innerHeight * 0.35);
    if (!resized) return;
    const { stage, hands, shop } = this,
      v = this.views.shelf;
    // the address bar of a phone comes and goes while one scrolls: that is no other window
    const size = [stage.w, stage.h, innerWidth].join();
    if (size !== this.size) {
      this.reader.again();
      this.log?.resized();
    }
    this.size = size;
    this.age();
    hands.place(v, this.narrow);
    shop.see(v, stage.w, stage.h, hands.walls());
  }
  // may the visitor's hand reach in? (while the view is here, or nearly)
  reach(free) {
    this.hands.free = free;
    if (!free) {
      this.shop.point(null);
      this.shop.hand.point(null);
      this.stage.canvas.style.cursor = ""; // whoever pointed at a can and scrolled on: further down nothing can be taken, so the pointer is a plain arrow there
    }
    this.root.classList.toggle("near", free);
  }

  // ---- what the page says about the last reading. this.text: when it was, also for the drawn telephones. On the phone the line stands right over the numbers and the list lies below the window:
  // there it first tells for a minute what has just happened, in the longest words that find room (news: the longest first)
  tell(t, news = null) {
    this.text = t;
    this.line.textContent = t;
    if (this.narrow && news)
      for (const n of news) {
        this.line.textContent = n;
        if (this.line.scrollWidth <= this.line.clientWidth) return;
      }
    this.line.textContent = t;
  }
  newsOf(name, before, now) {
    return [`${name} ${W.saying(before, now)}`, name + W.short(before, now)];
  }
  age() {
    if (this.when.classList.contains("old") || !this.readAt) return;
    const ms = Date.now() - this.readAt;
    this.tell(W.lastReading(ms), ms < 60000 ? this.news : null);
    // whoever paints a telephone hears of it after a reading and when its time has another name, not with every step of a window that is being drawn larger
    if (this.told === this.text) return;
    this.told = this.text;
    if (this.reader.last) for (const f of this.page.onReading) f(this.reader.last, this.text);
  }
  listen() {
    const { shop, reader, list, when, see, page } = this;
    // the visitor touches something: from now on the list tells what was there before, and says that the camera has not looked again yet
    shop.onTouch = (kind) => {
      if (kind === "turn" || this.log?.touched(kind)) return; // the photos turn the shelf to another moment, and back: that is no touch
      this.photos();
      this.rush();
      reader.touch();
      this.log?.forget();
      list.close();
      this.hands.walls();
      when.classList.add("old");
      this.tell(W.AGAIN);
      if (kind === "box") this.boxed = true;
      clearTimeout(this.next);
      this.hands.heard();
      this.hands.refresh();
    };
    for (const n of ["scroll", "keydown"]) addEventListener(n, () => this.hasten(), { passive: true });
    shop.onChange = () => this.hands?.refresh();
    // the shelf is read: the first time number by number, later only what is new travels into the list; then the photo goes into the log
    reader.onPass = (k, result) => list.write(k, result[k]);
    reader.onSeen = (result, atOnce) => {
      const changed = differ(result, reader.last);
      if (!changed.length) return;
      if (this.log) this.log.shoot(result, reader.last, changed, atOnce);
      else this.missed = [result, reader.last, changed];
    };
    reader.onLanded = () => this.log?.land();
    reader.slot = () => this.slot();
    reader.paper = (now) => this.log?.step(now) ?? false;
    reader.onTold = () => {
      this.readAt = Date.now();
      when.classList.remove("old");
      this.tell(W.lastReading());
    };
    reader.onDone = (result, before, open = []) => {
      const changed = before ? differ(result, before) : [];
      list.put(result, open);
      if (changed.length) this.log?.land(); // less movement, or nobody has seen the reading: no number has travelled, the photo follows now
      if (!this.readAt) reader.onTold();
      const [k] = [...changed].sort((a, b) => W.weight(result[b]) - W.weight(result[a]));
      this.news = changed.length ? this.newsOf(NAMES[k], before[k], result[k]) : null;
      this.told = null; // a new reading: everybody hears of it
      this.root.classList.add("read");
      this.age();
      try {
        sessionStorage.setItem("shelf-seen", "1");
      } catch {
        /* not allowed: then the opening plays every time */
      }
      if (changed.length) {
        see.hidden = false;
        // the box is spoken of only when there is quiet again: at this moment the numbers have just changed and the way to the photo has come
        clearTimeout(this.next);
        if (!this.boxed && !this.narrow) this.next = setTimeout(() => !this.narrow && this.hands.invite(true), 4000);
      }
      page.say(W.heard(NAMES, result, before, reader.filled));
    };
    // The photo is shown where one can see it: the page goes to the slot, there it comes out, and the keyboard goes along.
    see.addEventListener("click", async (e) => {
      e.preventDefault();
      const log = await this.photos();
      log.show();
      log.sheets[0]?.button.focus({ preventScroll: true });
    });
  }
  // The paper is a chunk of its own: fetched in a quiet moment (tryouts), at the first touch, or as soon as somebody scrolls that way
  photos() {
    return (this.coming ??= import("../changes.js").then(({ Changes }) => {
      this.log = new Changes(this.page, this);
      this.hands.more = () => this.log.walls();
      const q = this.missed;
      this.missed = null;
      if (q && this.reader.last === q[0] && this.reader.due === Infinity) {
        this.log.shoot(...q, true);
        this.log.land();
      } // a change was read before the paper was here (a slow line): its photo is taken now, if nobody has touched the shelf since
      return this.log;
    }));
  }
  tryouts() {
    return [async () => (await this.photos()).warm(), () => this.log?.first(this.openedHere)];
  }
  // where a new number goes while the list is out of sight: into the right end of the slot
  slot() {
    const e = $(".log .slot"),
      box = () => e.getBoundingClientRect();
    if (this.narrow || $(".rows").getBoundingClientRect().bottom >= 90 || !box().width || box().y < 8) return null; // (gone out at the top: a number does not fly out of the window)
    return {
      spot: (w) => ({ x: box().right - 46 - w / 2, y: box().y - 2, w, h: 24 }),
      frame: () => ({ x: box().right - 68, y: box().y + 9, w: 44, h: 2 }),
    };
  }
  // back from another page of the same visit: read already, nothing to show
  settled() {
    const { reader } = this,
      write = reader.onPass;
    reader.onPass = () => {};
    reader.settle();
    reader.onPass = write;
  }

  // ---- the opening: light first, the goods are set down, and at its second 1.0 the shelf is read for the first time
  open() {
    const { shop, stage } = this,
      { director } = this.page;
    director.before(0, performance.now());
    shop.opening = { play: new Arrival(shop.hand, { night: this.theme.dark }), ms: 0 };
    shop.pose(0);
    director.after(0, performance.now());
    stage.render();
  }
  rush() {
    const o = this.shop.opening;
    o?.play.rush(o.ms);
  }
  // Somebody scrolls on, presses a key or the wall switch, or the window changes, while the opening still plays: everything is in its place within 120 ms and the numbers stand there
  hasten() {
    if (!this.shop.opening || this.shop.opening.play.over < Infinity) return;
    this.rush();
    if (!this.reader.last) this.reader.settle();
  }
  flip() {
    this.hasten();
    return false; // the switch itself is the visitor's theme here
  }

  // ---- as a place
  // Another place takes over, or the door opens: what the hand holds goes home, the shelf stands as it is now and not as on an old photo, what is due is read; nothing is in the air when the flight begins
  leave() {
    const { hand } = this.shop;
    this.rush();
    hand.cancel();
    this.log?.leave();
    this.reader.settle();
    hand.settle();
  }
  enter() {
    this.log?.enter();
  }
  step() {
    const { director } = this.page;
    if (!this.coming && director.yNow > innerHeight * 0.1) this.photos();
    this.hands.aside(director.yNow);
    if (this.calm) {
      const t = this.hour(director.yNow);
      if (this.shone !== undefined && this.shone !== t && !this.shop.opening && !this.log?.past) director.melt({ ms: 180 });
      this.shone = t;
    } else this.shone = undefined;
    return false;
  }
  // morning on the first screen, a little later at the log; there it stays until the next place takes off. With less movement the sun does not wander over the counter with the scroll: two hours, two finished pictures
  hour(y) {
    if (this.calm) return y < 0.6 * this.top ? 0.15 : 0.35;
    return this.page.director.hour(y, [[0, 0.15], [this.top, 0.35]]);
  }
  look() {
    const o = this.shop.opening,
      f = o?.now,
      t = this.hour(this.page.director.yNow),
      light = { t: this.log?.hour(t) ?? t }; // an old photo has the light of its hour
    if (f) {
      if (o.play.night) light.lamp = f.lamp;
      else light.shutter = f.shutter;
    }
    return { view: this.views.shelf, light };
  }
  draw() {
    const o = this.shop.opening,
      { reader } = this;
    if (o?.now && !o.play.again && !reader.last && !reader.busy && o.ms >= TIMES.led[0] && o.play.over === Infinity) reader.begin();
    return false;
  }
  spots() {
    return { top: 0, changed: this.y(this.section) };
  }
}
