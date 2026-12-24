// The way out to the real pages: /login/ and /register/. Every `Log in` is a plain link and works as one: without this script, in a new tab, with less movement, on a machine without a live shelf.
// With the shelf alive a press plays the door first (places/door.js: the picture goes there, door-way.js: the words), and then the real page opens, with the same picture and the words in the same place.
// The page keeps where one was: whoever comes back stands there again.
const WAYS = { "/login/": "login", "/register/": "register" };
const NARROW = matchMedia("(max-width: 760px), (max-width: 1000px) and (orientation: portrait)");
const PLACE = "landing-at"; // history.state of this page: { [PLACE]: scrollY }, written when somebody leaves through the door

export class Route {
  constructor() {
    this.root = document.documentElement;
    this.step = null; // "login" or "register" while the door is open, which is only until the real page is there
    this.held = 0;
    this.pressed = null;
    this.cut = false; // the door closes without a way back in the picture (somebody comes back from the real page)
    this.want = () => {}; // brings the code of the way (main.js)
    this.play = () => null; // { long(link), ghosts(link), enter(step, pressed, ghosts), stop() } while the living shelf can play the way (places/door.js)
    this.hear = new Set(); // hear: whoever wants to know, f(step or null, step before)
    this.asked = {};
    this.root.addEventListener("click", (e) => this.press(e));
    addEventListener("keydown", (e) => this.step && !["Tab", "Shift", "Control", "Alt", "Meta"].includes(e.key) && this.out()); // whoever types already waits for no flight
    addEventListener("pageshow", (e) => e.persisted && this.back());
    this.ahead();
  }
  press(e) {
    const link = e.target.closest?.("a[href]"),
      step = WAYS[link?.getAttribute("href")];
    if (this.step) {
      // a second press on the way: nobody has to watch it
      e.preventDefault();
      return e.detail > 1 ? undefined : this.out();
    }
    if (!step || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    this.fetch(link.getAttribute("href"), this.light(link));
    const play = this.asked[link.getAttribute("href")].there && this.play(link);
    if (!play) return this.hand(link);
    e.preventDefault();
    const r = link.getBoundingClientRect(),
      ghosts = play.ghosts(link);
    this.to = link.href;
    this.pressed = { link, box: { x: r.x, y: r.y, w: r.width, h: r.height } };
    this.held = scrollY;
    this.playing = play;
    const long = play.long(link);
    this.go(step);
    play.enter(step, this.pressed, ghosts);
    this.timer = setTimeout(() => this.out(), long);
  }
  go(step) {
    const was = this.step;
    this.step = step;
    this.root.classList.toggle("at-door", !!step);
    scrollTo({ top: step ? 0 : this.held, behavior: "instant" });
    for (const f of this.hear) f(step, was);
  }
  out() {
    if (!this.to) return;
    clearTimeout(this.timer);
    const { to } = this;
    this.to = null;
    this.hand();
    // the page is short while the door is open, so the browser would remember the wrong place
    history.scrollRestoration = "manual";
    history.replaceState({ [PLACE]: this.held }, "");
    location.assign(to);
    this.timer = setTimeout(() => this.back(), 10000); // nobody came to fetch us: the line is dead, or the visitor has stopped it. Not to be left before a drawing of a form
  }
  // The light one stood in goes along: the real page shows its picture by day or by night, whatever the visitor's own theme is (the closing is always night)
  light(link = null) {
    return this.root.classList.contains("unlit") || link?.closest(".closing") ? "night" : "day";
  }
  hand(link) {
    try {
      sessionStorage.setItem("door", this.light(link));
    } catch {
      /* not allowed: then the real page takes the visitor's theme */
    }
  }
  // Back from the real page, and the browser has kept this one as it was: the door is gone, everything stands there at once
  back() {
    history.scrollRestoration = "auto";
    history.replaceState(null, "");
    try {
      sessionStorage.removeItem("door");
    } catch {
      /* as above */
    }
    if (!this.step) return;
    clearTimeout(this.timer);
    this.playing.stop();
    this.cut = true;
    this.go(null);
    this.pressed?.link.focus({ preventScroll: true });
    this.pressed = null;
  }

  // ---- The real page is fetched before anybody needs it: its text in a quiet moment, its scripts, letters and pictures as soon as somebody reaches for the link or stands at the end of the page. Then nothing white is ever seen
  ahead() {
    const near = (e) => {
      const link = e.target.closest?.("a[href]"),
        to = link?.getAttribute("href");
      if (WAYS[to]) this.fetch(to, this.light(link));
    };
    for (const n of ["pointerover", "touchstart", "focusin"]) addEventListener(n, near, { passive: true });
    if (navigator.connection?.saveData) return;
    const quiet = window.requestIdleCallback || ((f) => setTimeout(f, 1500));
    addEventListener("load", () => setTimeout(() => quiet(() => document.querySelector('a[href="/login/"]') && this.fetch("/login/")), 3000));
    new IntersectionObserver((all) => {
      // (both: a finger gives no sign before it touches a link, and by then it is too late to fetch the page)
      if (all.some((x) => x.isIntersecting) && document.querySelector('a[href="/login/"]')) for (const to of Object.keys(WAYS)) this.fetch(to, "night");
    }).observe(document.querySelector(".closing"));
  }
  // light: somebody is about to go there and will stand in it. Without it only the page itself is fetched
  fetch(to, light = null) {
    this.want();
    const link = (href) =>
      new Promise((ok) => {
        const e = Object.assign(document.createElement("link"), { rel: "prefetch", href, onload: ok, onerror: ok });
        if (!e.relList.supports("prefetch") || document.head.querySelector(`link[rel=prefetch][href="${href}"]`)) ok(); // (Safari does not know it: there fetch() alone fills the cache)
        else document.head.append(e);
      });
    const one = (this.asked[to] ??= { there: false });
    one.text ??= link(to)
      .then(() => fetch(to, { cache: "force-cache" }))
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(String(r.status)))))
      .then((t) => {
        one.there = !!t;
        return t;
      })
      .catch(() => {
        one.text = null; // not there: the link goes on by itself
        return "";
      });
    if (!light) return;
    // the picture behind the form (components/auth/door.css), the one for this window
    // Kept as a picture, not only as a file: the browser then has it at hand for the first picture of the real page, or its place is empty there for a moment
    this.behind = Object.assign(new Image(), { src: `/images/door/${NARROW.matches ? "nho" : "rong"}-${light === "night" ? "dem" : "ngay"}.avif` });
    this.behind.decode().catch(() => {});
    if (one.all) return;
    one.all = true;
    one.text.then((t) => {
      for (const [, href] of t.matchAll(/<(?:link|script)\b[^>]*?\b(?:href|src)="(\/[^"]+\.(?:css|js|woff2|avif|webp)[^"]*)"/g)) link(href.replaceAll("&amp;", "&"));
    });
  }
}
