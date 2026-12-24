// The door: the way of the picture to the real log in page. ../route.js opens it, ../door-way.js draws the words, css/door.css says where they stand; at its end the real page opens with this very picture behind its form.
// One rule: the large `Log in` at the end of the page leads into the night, whatever the visitor's own light is; every other way in keeps his light. By day the shutter comes down to thin
// lines of sun; by night the lamp over the shelf goes out and the telephone stands there as the last light (it never flies in: nobody carries it). From the shelf the view stays where it is.
import { Place } from "./place.js";
import * as way from "../door-way.js";
import { blendViews } from "../three/stage.js";
import { DOOR, OFF, STREET, clamp, ease, keys, mix, smooth } from "../evening/evening.js";
import { SLAT } from "../evening/light.js";
import { Telephone } from "../telephone.js";
import { Tall } from "../tall.js";
import { lens } from "./closing.js";

const HOUR = 0.15, // morning, as on the first screen
  EYES = 0.9, // s: eyes that get used to the dark (as in the closing)
  BACK = 0.7, // s: the wall switch takes the evening back
  OVER = 1.2, // s: then everything on the way in is done
  LOW = { t: [0, 0.6, 0], yaw: 9, pitch: 38, far: 40 }; // on a telephone: the first screen's view (views.js, narrow), but standing under the form

export default class Door extends Place {
  static id = "door";
  constructor(page) {
    super(page);
    this.tele = Telephone.of(page);
    this.tall = Tall.of(page);
    this.el = document.querySelector(".door");
    this.main = document.querySelector("main");
    this.top = 0; // where the frame of the picture was when somebody pressed (on a telephone it stands in the page)
    addEventListener("click", () => !this.route.step && (this.top = page.holder.getBoundingClientRect().top), true);
    this.eve = 0; // the evening of the closing over the visitor's own light, 0..1
    this.released = false;
    this.t = OVER;
    // how long one watches it before the real page opens (ms): until the last of it stands. By day it is the boxes that come last, by night the eyes that get used to the dark
    const long = (link) => (link.closest(".closing") ? DOOR.length : this.theme.dark ? EYES : DOOR.rest[1] + 0.05) * 1000;
    // less movement, a machine that cannot keep up, a picture that is not there yet: the link goes on by itself
    // (built: the telephone, which stands in the dark only)
    const able = (link) => (this.built || !(this.theme.dark || link.closest(".closing"))) && this.stage.ready && !this.stage.weak && !this.stage.lost && !page.director.plain && !document.documentElement.classList.contains("still");
    this.route.play = (link) => (able(link) ? { long, ...way } : null);
  }
  build(kit, world) {
    return this.tele.build(world);
  }
  redress() {
    this.tele.redress();
  }
  renew() {
    this.tele.renew();
  }

  // ---- the ways in
  way(other, coming) {
    if (!coming) return { by: "fade" };
    const link = this.route.pressed?.link;
    this.evening = other === "closing" && (!link || !!link.closest(".closing")); // (no link: Forward in the history. One stays in the light one is in)
    if (link && this.evening) return { by: "flight", ms: DOOR.length * 1000, ease: smooth, parts: { telephone: [0, 0.3] } }; // the view goes back to the first screen's place; on the way the room gets as dark as it will be
    return other === "shelf" && link ? { by: "own" } : { by: "fade" };
  }
  enter(from, how) {
    if (this.narrow) {
      this.tall.grow();
      this.cy = null;
    }
    const { now } = this.page.director;
    this.t = how?.by === "own" ? 0 : OVER;
    this.start = this.t === 0 && now ? { ...now.light } : null; // what the light was at the press: the hour, the lamp, a shutter that is still going up
    this.was = this.start && this.narrow ? { ...now.view, cy: now.view.cy + this.top } : null;
    this.page.recount?.();
    this.released = false;
    this.eve = from === "closing" && this.evening && !this.theme.dark ? 1 : 0;
    this.evening = false;
    if (this.theme.dark || this.eve) this.tele.fresh();
  }
  leave() {
    const { stage, page } = this,
      top = this.narrow && stage.fade ? page.holder.getBoundingClientRect().top : 0;
    if (top) {
      // the frame stands further down in the page again: the old picture stays where one saw it
      stage.fade.ride = true;
      page.director.left = page.director.yNow - top;
    }
    this.tall.release();
    this.eve = 0;
  }

  // ---- every picture
  // On a telephone: under the form, on the lower edge of the window; a long form pushes the shelf out, never the other way round (css/door.css has the same sums for the still picture)
  under() {
    const W = this.stage.w,
      row = this.el.offsetHeight,
      free = this.main.offsetHeight - row,
      s = W < 600 ? W / 6.5 : Math.min(W / 6.5, Math.max(W / 10.9, free / 7.9));
    return { s, cy: row + Math.max(22 - 0.967 * s, free - 8.667 * s) + 3.379 * s };
  }
  step(dt) {
    const was = [this.t, this.eve];
    let moves = false;
    if (this.narrow) {
      moves = !this.tall.grow();
      const { s, cy } = this.under();
      this.size = s;
      this.cy = this.cy === null || this.calm || Math.abs(cy - this.cy) < 0.3 ? cy : cy + (this.cy - cy) * Math.exp(-14 * dt);
      moves ||= this.cy !== cy;
    }
    this.t = Math.min(OVER, this.t + dt);
    if (this.released) this.eve = Math.max(0, this.eve - dt / BACK);
    return moves || was.some((v, i) => v !== [this.t, this.eve][i]);
  }
  look() {
    const { t, start, theme } = this,
      night = Math.max(theme.x, smooth(this.eve)),
      k = smooth(t / DOOR.shutter);
    let view = this.views.shelf;
    if (this.narrow) {
      const low = lens({ ...LOW, s: this.size, cx: this.stage.w * 0.5 + 0.27 * this.size, cy: this.cy }, this.stage.h);
      view = this.was ? blendViews(this.was, low, ease(t / DOOR.shutter)) : low;
    }
    return {
      view,
      light: {
        t: start ? mix(start.t, HOUR, k) : HOUR,
        shutter: mix(start?.shutter ?? 1, 0, k),
        slats: 1,
        slat: SLAT,
        lamp: start ? start.lamp * keys(OFF, t) : 0,
        street: start ? mix(start.street, STREET, smooth(t / EYES)) : STREET,
        screen: this.tele.lamp(night * (start ? clamp(t / 0.2) : 1)),
      },
      mood: this.eve > 0 ? { night, page: null, ink: night > 0.5 ? 1 : 0, rocker: this.released } : null,
      set: { telephone: night * (start ? smooth(t / 0.2) : 1) },
    };
  }
  // the switch: whoever came out of the evening gets his own day back; otherwise it is the theme's, as everywhere
  flip() {
    if (!this.eve || this.released) return false;
    this.released = true;
    return true;
  }
}
