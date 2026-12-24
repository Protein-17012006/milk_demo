// The shop's light: one number from 0 (open, daylight) to 1 (closed, the strip over the shelf). Page colours and picture follow it together.
// The visitor's own choice is this.dark and this.x. A place can lay a state of its own over it (wear): scrolling away brings the visitor's own light back, because it has never changed.
import { smooth, clamp } from "./motion.js";

const KEY = "milk-theme"; // "light" or "dark": the visitor's choice for the whole site (lib/theme.ts); anything else: as the system has it
const stored = () => {
  try {
    const t = localStorage.getItem(KEY);
    return t === "light" || t === "dark" ? t : null;
  } catch {
    return null;
  }
};
const DAY = [0xe4, 0xe9, 0xe7],
  NIGHT = [0x10, 0x1b, 0x2f],
  SLOW = matchMedia("(prefers-reduced-motion: reduce)");

export class Theme {
  constructor(button) {
    this.button = button;
    this.root = document.documentElement;
    this.dark = this.root.classList.contains("dark");
    this.x = this.dark ? 1 : 0;
    this.mood = null;
    this.onMove = this.onDraw = () => {};
    this.ask = () => false; // the place that has the say may answer the switch itself (director.js)
    button.addEventListener("click", () => {
      if (this.ask()) this.onMove();
      else this.turn(!this.dark);
    });
    // the system turns, or another page of the site has another choice now: also while this one lay in the browser's page cache
    const system = matchMedia("(prefers-color-scheme: dark)"),
      follow = () => {
        const dark = stored() ? stored() === "dark" : this.chosen ? this.dark : system.matches;
        if (dark !== this.dark) this.turn(dark, true);
      };
    system.addEventListener("change", follow);
    for (const n of ["storage", "pageshow"]) addEventListener(n, follow);
    this.apply();
  }
  turn(dark, system) {
    if (!system) {
      this.chosen = true;
      try {
        localStorage.setItem(KEY, dark ? "dark" : "light");
      } catch {
        /* not allowed: then the choice holds as long as this page */
      }
    }
    this.root.classList.add("both"); // the still picture of the other half of the day, too (css/still.css)
    this.dark = dark;
    this.root.classList.toggle("dark", dark);
    this.from = this.x;
    this.t = 0;
    this.time = SLOW.matches ? 0.12 : 0.7;
    this.apply();
    this.onMove();
  }
  get moving() {
    return this.x !== (this.dark ? 1 : 0);
  }
  step(dt) {
    if (!this.moving) return false;
    this.t += dt;
    const u = clamp(this.t / this.time),
      to = this.dark ? 1 : 0;
    this.x = u >= 1 ? to : this.from + (to - this.from) * smooth(u);
    this.apply();
    this.onDraw();
    return true;
  }
  // The state of a place on top: { night 0..1, page [r, g, b] or null, ink 0|1, rocker }; null: none. The page's colours follow night; page and ink are only set where they are not simply its mixture
  wear(mood) {
    const was = this.mood;
    if (!mood && !was) return;
    const same = mood && was && ["night", "ink", "rocker"].every((k) => mood[k] === was[k]) && String(mood.page) === String(was.page);
    if (same) return;
    this.mood = mood;
    this.apply();
  }
  apply() {
    const { style, classList } = this.root,
      m = this.mood,
      x = m ? m.night : this.x,
      lit = m ? m.rocker : !this.dark,
      set = (n, v) => (v === null ? style.removeProperty(n) : style.setProperty(n, v));
    this.page = m?.page ? `rgb(${m.page.map(Math.round).join(" ")})` : this.pageOf(x);
    set("--night", x.toFixed(4));
    set("--page", m?.page ? this.page : null);
    set("--i", m ? `${m.ink * 100}%` : null);
    classList.toggle("unlit", !lit);
    this.button.setAttribute("aria-checked", String(lit));
  }
  // the page as it is at this moment, whoever has the say: its colour [r, g, b], how dark, which ink
  get now() {
    const m = this.mood,
      night = m ? m.night : this.x;
    return { page: m?.page ?? this.rgb(night), night, ink: m ? m.ink : night > 0.5 ? 1 : 0 };
  }
  rgb(x) {
    return DAY.map((v, i) => v + (NIGHT[i] - v) * x);
  }
  pageOf(x) {
    return `rgb(${this.rgb(x).map(Math.round).join(" ")})`;
  }
  // The colours of the marks at this moment, for a photo: the page mixes them, an element nobody sees tells the result.
  get ink() {
    this.probe ??= this.root.appendChild(Object.assign(document.createElement("i"), { hidden: true }));
    const of = (n) => {
      this.probe.style.color = `var(${n})`;
      return getComputedStyle(this.probe).color;
    };
    return { page: this.page, mark: of("--mark"), tag: of("--button"), none: of("--none"), ink: of("--ink"), hair: of("--hair"), corners: of("--corners") };
  }
}
