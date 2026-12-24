// The reading. A second after the last touch, when everything has come to rest, the line of light crosses the shelf once; behind it the outlines snap round every unit, draw together into
// the count beside the paper ticket, and a number that is new travels along a thin line into its row of the list. How all of that looks at any moment is scan/course.js; here is only
// when it begins, what it is told, and that a touch always wins.
import * as D from "./scan/signs.js";
import * as A from "./scan/light-line.js";
import "./scan/course.js";
import { U } from "./three/light.js";
import { Marks } from "./marks.js";

DocKe.css = true; // the digits of its tags are in css/hero.css (.dk)

const WAIT = 1000,
  NS = "http://www.w3.org/2000/svg";
const group = (into) => {
  const g = document.createElementNS(NS, "g");
  into.append(g);
  return g;
};

export class Reader {
  // svg: the layer over the picture (under the words); list: the list in the page; led: the light on the small camera before the time of the reading
  constructor(shop, { svg, list, led }) {
    Object.assign(this, { shop, svg, list, led, run: null, due: Infinity, last: null, paused: false, t: 0 });
    this.marks = new Marks(group(svg));
    this.onPass = this.onSeen = this.onTold = this.onLanded = this.onDone = () => {};
    // For What changed. slot(): where a new number goes while the list is out of sight, { spot, frame } like a row of the list, or null. paper(now): the photos, asked in every picture whoever has the say. held: see hold()
    this.slot = () => null;
    this.paper = () => false;
    this.held = false;
    this.top = document.createElementNS(NS, "svg");
    this.top.setAttribute("class", "marks over");
    this.top.setAttribute("aria-hidden", "true");
  }
  get narrow() {
    return this.shop.layout.narrow;
  }
  // A newly filled shelf: nothing read yet, but we know what was put there.
  fresh() {
    this.stop();
    this.due = Infinity;
    this.last = null;
    this.filled = this.count();
    (this.narrow ? this.svg.parentNode : document.body).append(this.top);
  }
  // What the camera can count now: a number per product, or null where it cannot see.
  count() {
    return this.shop.hand.count();
  }
  // Somebody touched the shelf: whatever was read before is old now. If the very first reading was not finished yet, it counts as done with what stood there before the touch.
  touch() {
    this.stop();
    if (!this.last) {
      const all = this.filled;
      all.forEach((_, k) => this.onPass(k, all));
      this.last = all;
      this.onDone(all, null);
    }
    this.soon(WAIT);
  }
  // The next reading comes in so many milliseconds; the picture may be asleep until then.
  soon(ms) {
    this.due = performance.now() + ms;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.shop.stage.wake(), ms + 20);
  }
  // Everything lets go. What has already arrived in the list stays there.
  stop() {
    const q = this.run;
    this.run = null;
    this.shop.hand && (this.shop.hand.reading = false);
    if (U.uRead.value.y) {
      U.uRead.value.y = 0;
      this.shop.stage.draw = true;
    }
    this.led.style.opacity = 0;
    this.marks.clear();
    if (!q?.read) return;
    const there = q.read.T.there,
      landed = there.length > 0 && q.ms >= Math.max(...there),
      ghosts = [q.under, q.top].map((g) => {
        const c = g.cloneNode(true);
        g.after(c);
        return c;
      });
    q.read.draw(landed ? q.read.over + 1e4 : -1);
    q.under.remove();
    q.top.remove();
    for (const c of ghosts)
      c.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 120 }).onfinish = () => {
        c.remove();
        this.ride();
      };
    if (landed) this.finish(q);
    else this.list.put(q.before, []);
  }
  // The layer over the words goes along with the page while somebody scrolls. The browser moves the page first and asks us for the next picture afterwards: a layer that stood still in the window was always one
  // picture late, and the frame round a row lay across its words. (Nothing is drawn: it lies at the top, or the page behind the door would be as long as the scroll was)
  ride() {
    this.top.style.translate = this.run && !this.narrow ? `0 ${scrollY}px` : ""; // (on a phone it lies in the picture)
  }
  finish(q) {
    const before = this.last;
    this.last = q.after;
    this.told(q);
    this.onDone(q.after, before, q.open);
  }
  told(q) {
    if (!q.told) {
      q.told = true;
      this.onTold();
    }
  }
  begin() {
    this.due = Infinity;
    const { shop, narrow } = this,
      after = this.count(),
      before = this.last || after,
      q = (this.run = { after, before, first: !this.last, ms: 0, seen: false, told: false }),
      night = U.uNight.value > 0.5;
    shop.hand.reading = true;
    this.t = 0;
    U.uReadMark.value.set(night ? D.MARK.night.mark : D.MARK.day.mark);
    U.uRead.value.set(0, 0, 1 / shop.stage.view.s, night ? 1 : 0);
    q.changed = after.map((_, k) => k).filter((k) => after[k] !== before[k]);
    q.open = this.list.choose(after, q.changed);
    const slot = narrow ? null : this.slot();
    q.slot = !!slot;
    if (shop.calm || q.first) {
      this.marks.start(shop, after);
      return;
    }
    // the rows of the list as the reading moves them; on the phone the numbers right under the shelf. The layer over the words lies in the picture there, so its boxes are counted from its edge
    const make = narrow ? DocKe.cells(D, before) : DocKe.rows(D, before),
      edge = () => this.svg.getBoundingClientRect().y,
      shift = (r) => ({ ...r, y: r.y - edge() }),
      rows = (k) => {
        const c = make(k);
        return narrow
          ? {
              ...c,
              spot: (w) => shift(c.spot(w)),
              frame: () => shift(c.frame()),
              // the list under the shelf holds the same product: it says the new number in the same picture as the cell (scan/course.js, cells: 20 ms after the tag has landed), or for a second the page tells two
              at: (p, o) => {
                c.at(p, o);
                if (o.ms > o.there + 20) this.list.turn(k, p.count, q.open.includes(k));
              },
            }
          : {
              ...c,
              at: (p, o) => {
                c.at(p, o);
                if (!q.open.includes(k)) this.list.shut(k);
              },
            };
      };
    const layer = {
      canvas: {
        style: {
          setProperty: (_, v) => {
            if (v === "none" && U.uRead.value.y) {
              U.uRead.value.y = 0;
              shop.stage.draw = true;
            }
          },
        },
      },
      draw: ({ x, on }) => {
        U.uRead.value.x = x;
        U.uRead.value.y = on;
        U.uReadDpr.value = shop.stage.ratio;
        shop.stage.draw = true;
      },
    };
    q.under = group(this.svg);
    q.top = group(this.top);
    DocKe.create({
      D,
      A,
      layer,
      info: shop.info,
      view: shop.stage.view,
      H: shop.stage.h,
      before,
      after,
      under: q.under,
      top: q.top,
      rows: slot ? null : rows,
      ...(slot ? { to: () => slot, stay: 0 } : {}),
      night,
      dot: this.led,
      when: (done) => {
        if (done) this.told(q);
      },
    }).then((read) => {
      if (this.run === q) q.read = read;
      else {
        q.under.remove();
        q.top.remove();
      }
    });
  }
  // The shelf goes out of sight with a reading due or running: it is read at once, without the show, so that nothing below tells an old story.
  settle() {
    const running = !!this.run;
    if (this.last && !running && this.due === Infinity) return;
    const was = this.last;
    this.stop();
    if (this.last !== was) {
      this.due = Infinity;
      return;
    }
    this.due = Infinity;
    this.shop.settled();
    const after = this.count(),
      before = this.last,
      changed = before ? after.map((_, k) => k).filter((k) => after[k] !== before[k]) : [];
    if (before) this.onSeen(after, true);
    else after.forEach((_, k) => this.onPass(k, after));
    this.last = after;
    this.onTold();
    this.onDone(after, before, this.list.choose(after, changed));
  }

  // The window has another size: what was drawn for the old one lets go; if its numbers have not arrived yet, the shelf is read again after a second. (The first reading finds its places anew in every picture)
  again() {
    const was = this.last;
    if (!this.run || !was) return;
    this.stop();
    if (this.last === was) this.soon(WAIT);
  }
  // The shelf shows an earlier moment: nothing is read meanwhile. What was due or running is read afterwards
  hold(on) {
    this.held = on;
    if (on && this.run) {
      const was = this.last;
      this.stop();
      if (this.last === was) this.due = 0;
    }
    if (!on && this.due < Infinity) this.soon(WAIT);
  }

  step(dt, now) {
    const more = this.read(dt, now);
    return this.paper(now) || more;
  }
  read(dt, now) {
    if (!this.run) {
      if (now >= this.due && !this.paused && !this.held) {
        if (!this.shop.still) return true;
        this.begin();
      }
      return !!this.run;
    }
    const q = this.run;
    q.ms += dt * 1000;
    if (this.shop.calm) return this.calmStep(q);
    if (q.first) return this.firstStep(q);
    if (!q.read) return true;
    this.ride();
    q.read.draw(q.ms);
    if (!q.seen && q.ms > q.read.T.swept + 170) {
      q.seen = true;
      this.onSeen(q.after);
    }
    if (!q.landed && q.changed.length && q.ms > q.read.T.there[0] + (q.slot ? 60 : 0)) {
      q.landed = true;
      this.onLanded();
    } // the first new number is where it belongs: now the photo may come out
    if (q.ms > q.read.over + 60) {
      this.run = null;
      this.shop.hand.reading = false;
      q.under.remove();
      q.top.remove();
      this.ride();
      this.led.style.opacity = 0;
      this.finish(q);
    }
    return !!this.run;
  }
  // The first reading belongs to the arrival (arrive.js): a quicker line, the numbers appear in their rows as it leaves each product, nothing travels: all six are new.
  firstStep(q) {
    const L = this.shop.layout,
      half = L.total / 2 + A.READING.margin,
      { sweep: SWEEP, write, hold, off } = D.MARK.first,
      ms = q.ms - 80,
      v = (2 * half) / SWEEP,
      passes = (x) => (x + half) / v,
      on = D.clamp(ms / 90) * (1 - D.clamp((ms - SWEEP) / 140));
    U.uRead.value.x = Math.min(half, -half + v * ms);
    U.uRead.value.y = ms > 0 ? on : 0;
    U.uReadDpr.value = this.shop.stage.ratio;
    if (ms < SWEEP + 160) this.shop.stage.draw = true;
    this.led.style.opacity = Math.sin(Math.PI * D.clamp(q.ms / 160)).toFixed(3);
    const M = this.marks,
      end = (k) => passes(L.zones[k].x + L.zones[k].reach) + write;
    M.place();
    M.draw(
      (k, n) => {
        const u = M.at[k].units[n]?.unit;
        return ms - (u ? passes(u.p.x + L.size[u.kind].w / 2) + 25 * u.row : passes(L.zones[k].x + L.zones[k].reach));
      },
      (k) => 1 - D.clamp((ms - end(k) - hold) / off),
      () => 0,
    );
    q.passed ??= 0;
    while (q.passed < L.zones.length && ms > end(q.passed)) this.onPass(q.passed++, q.after);
    if (ms > SWEEP + 60) this.told(q);
    if (ms > end(L.zones.length - 1) + hold + off) {
      this.run = null;
      this.shop.hand.reading = false;
      M.clear();
      U.uRead.value.y = 0;
      this.finish(q);
    }
    return !!this.run;
  }
  // Less movement: no line of light, nothing travels; the marks stand there for a moment, then the numbers.
  calmStep(q) {
    const t = q.ms / 1000;
    this.marks.place();
    this.marks.still(D.clamp(t / 0.15) * (1 - D.clamp((t - 1.35) / 0.15)));
    this.led.style.opacity = (D.clamp(t / 0.1) * (1 - D.clamp((t - 0.35) / 0.15))).toFixed(3); // the camera's light blinks here, too: once, and nothing moves
    if (!q.seen && t > 0.2) {
      q.seen = true;
      if (!q.first) this.onSeen(q.after);
    }
    if (!q.said && t > 0.5) {
      q.said = true;
      if (q.first) q.after.forEach((_, k) => this.onPass(k, q.after));
      this.finish(q);
    }
    if (t > 1.5) {
      this.run = null;
      this.shop.hand.reading = false;
      this.marks.clear();
    }
    return !!this.run;
  }
  get busy() {
    return !!this.run;
  }
}
