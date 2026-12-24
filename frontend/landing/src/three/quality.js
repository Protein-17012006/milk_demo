// How much the picture may cost on this machine: four steps, and the rule that chooses. Nothing here changes what the page can do, only how fine the picture is.
//   full    every detail; at rest 16 shifted pictures are averaged. On a computer at least 1.5 pixels per pixel of the page: with one, the edges of the wires show steps as soon as something moves
//   medium  at most 1.25 pixels per pixel, a fixed soft edge for the shadow, the sun is not mirrored in the counter
//   light   one pixel per pixel, no bumps, a plain shadow edge, chrome mirrors only the room, the soft light is counted for every second picture
//   still   no live picture: photographs, day and night, that melt into each other (css/still.css). The list, the words and Log in are all there
// looks: how often one pixel of a wire of the basket looks at its light, side by side across the wire (materials.js, wireMaterial): that keeps it steel while something moves. Finer pictures do not: with 2 pixels per pixel
// and one look the wires were still a rope, and with the looks 2 cost a third more of the card and look no better on a screen of 1.25 or 1.5 (measured)
// The rule: 1. a first guess from what the graphics card says of itself and from what the visitor has asked for (less data, no WebGL). 2. As soon as the first picture is there, three pictures are timed, before
// any goods arrive: too slow for 60 a second means a step down, at once, then fewer pixels while things move. 3. While things move the pace is watched: first fewer pixels, then a step down. It never goes up again during a visit, so nothing changes
// back and forth; the step that was right is remembered for the next page of the visit.
import * as THREE from "three";
import { how, posts, capMaterial, goodsMaterial, thingMaterial, wireMaterial, pageMaterial } from "./materials.js";
import { feet } from "./goods.js";
import { Shade } from "./shade.js";
import { Cache } from "./cache.js";
import { U } from "./light.js";

export const STEPS = {
  full: { live: true, most: 2, least: 1.5, phone: 3, SHADOWS: 10, NEAR: 0, BUMPS: 1, GROUND: 1, CHROME: 1, shade: 2048, slices: 20, rests: 16, looks: 4, every: 1 },
  medium: { live: true, most: 1.25, phone: 2, SHADOWS: 4, NEAR: 0, BUMPS: 1, GROUND: 0, CHROME: 1, shade: 1024, slices: 14, rests: 8, looks: 4, every: 1 },
  light: { live: true, most: 1, phone: 1.5, SHADOWS: 1, NEAR: 0, BUMPS: 0, GROUND: 0, CHROME: 0, shade: 1024, slices: 10, rests: 4, looks: 3, every: 2 },
  still: { live: false },
};
const ORDER = ["full", "medium", "light", "still"],
  KEY = "chat-luong",
  BUDGET = 11; // milliseconds a picture may take, all in all, so that 60 a second are safe

export class Quality {
  constructor(stage) {
    this.stage = stage;
    this.onChange = () => {};
    this.slow = this.seen = 0;
    const q = new URLSearchParams(location.search).get(KEY) || (location.hash.match(/chat-luong=(\w+)/) || [])[1];
    this.asked = ORDER.includes(q);
    let was = null;
    try {
      was = sessionStorage.getItem(KEY);
    } catch {
      /* not allowed: then without memory */
    }
    this.name = this.asked ? q : ORDER.includes(was) ? was : this.guess();
  }
  get step() {
    return STEPS[this.name];
  }
  guess() {
    const { card, weak, gl } = this.stage,
      c = gl.getContext(),
      soft = c.getExtension("EXT_color_buffer_float") || c.getExtension("EXT_color_buffer_half_float");
    if (navigator.connection?.saveData || weak || !soft) return "still"; // asked for less data; no graphics card at all (one picture then takes the processor 0.4 s and scrolling suffers); or a card that cannot hold the light
    if (
      /HD Graphics|Mali-(4|T|G[35])|Adreno.*\b([345]\d\d|61\d)\b|PowerVR|GeForce (8|9|GT ?[1-7])\d{2}\b|Radeon HD|Radeon\(TM\) R[2-7]\b/i.test(card) ||
      (navigator.deviceMemory || 8) <= 2
    )
      return "light"; // old graphics inside the processor: light looks nearly the same, and nothing has to be translated twice
    const phone = matchMedia("(pointer: coarse)").matches && innerWidth < 1100;
    if (phone ? !/Apple|Adreno.*\b[78]\d\d\b|Immortalis|Mali-G7[1-9]\d/i.test(card) : /Iris(?!.*Xe)|Radeon\(TM\) (Graphics|Vega)|Radeon Vega/i.test(card))
      return "medium";
    return "full";
  }
  open(light) {
    const s = this.step,
      dpr = window.devicePixelRatio || 1,
      st = this.stage;
    for (const k of Object.keys(how)) how[k] = s[k];
    this.plain = Math.min(dpr, innerWidth < 600 ? s.phone : s.most) * (st.weak ? 0.75 : 1);
    st.most = innerWidth < 600 || st.weak || !s.least ? this.plain : Math.max(this.plain, s.least);
    st.ratio = st.most;
    st.rests = st.weak ? 0 : s.rests;
    U.uLooks.value = s.looks;
    st.every = s.every;
    this.light = light;
    this.old = [this.shade, this.cache];
    this.shade = s.shade ? new Shade(st.gl, U, s.shade) : null;
    this.cache = new Cache(st.gl, U, { ...posts, ...feet }, { slices: s.slices, shadows: !!s.shade });
    document.documentElement.dataset.quality = this.name;
    this.slow = this.seen = 0;
  }
  // One of everything the first screen is made of, without pictures: so the programs can be translated while the packs are still on their way
  sample(theme) {
    const s = new THREE.Scene(),
      g = new THREE.BufferGeometry(),
      add = (m) => {
        const o = new THREE.Mesh(g, m);
        o.frustumCulled = false;
        s.add(o);
      },
      none = { wrapUV: [0, 0, 1, 1] };
    for (const m of [
      goodsMaterial(none),
      thingMaterial({}),
      thingMaterial({ clear: true }),
      capMaterial(),
      thingMaterial({ many: true }),
      wireMaterial(),
      pageMaterial(),
    ])
      add(m);
    if (this.shade) for (const [many, side] of [[true], [false], [false, THREE.DoubleSide]]) add(this.shade.material(1, many, side));
    add(this.cache.of[theme ? 1 : 0].children[0].material);
    add(this.light.scene.children[0].material);
    add(this.light.scene2.children[0].material);
    return s;
  }
  // How long the card works on one picture with everything that moves (ms). Where the browser can ask the card (timer query), this is the card's own time, else the time until a pixel comes back.
  async time() {
    const st = this.stage,
      g = st.gl.getContext(),
      x = (this.clock ??= g.getExtension("EXT_disjoint_timer_query_webgl2")),
      px = new Uint8Array(4),
      all = () => {
        this.stir?.();
        st.render();
      },
      back = () => g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, px);
    all();
    all();
    if (x) {
      const q = g.createQuery();
      g.beginQuery(x.TIME_ELAPSED_EXT, q);
      for (let i = 0; i < 4; i++) all();
      g.endQuery(x.TIME_ELAPSED_EXT);
      g.flush(); // and then ask now and then. Reading a pixel back would hold the page until the card has done all of it (0.13 s at the first picture), and somebody may be scrolling
      for (let i = 0; i < 100 && !g.getQueryParameter(q, g.QUERY_RESULT_AVAILABLE); i++) await new Promise((ok) => setTimeout(ok, 4));
      if (g.getQueryParameter(q, g.QUERY_RESULT_AVAILABLE) && !g.getParameter(x.GPU_DISJOINT_EXT)) {
        const ms = g.getQueryParameter(q, g.QUERY_RESULT) / 4e6;
        g.deleteQuery(q);
        if (ms > 0) return ms;
      }
    }
    back();
    let least = 1e9;
    for (let i = 0; i < 4; i++) {
      const t = performance.now();
      all();
      back();
      least = Math.min(least, performance.now() - t);
    }
    return least;
  }
  // after the first picture: is this step right? Then the programs for the other half of the day, so that the switch finds them ready.
  async first() {
    if (this.name === "full" && /RTX|GTX 1\d|Radeon (RX|Pro)|Apple M\d|Iris.*Xe|\bArc\b/i.test(this.stage.card)) {
      this.later();
      return;
    } // known to be quick: no need to wait for the clock, the watch below is enough
    this.took = await this.time();
    if (this.asked) {
      this.later();
      return;
    }
    if (this.took > BUDGET && this.stage.most > this.plain) {
      this.stage.most = this.stage.ratio = this.plain; // finer than the window only where it costs nothing: before anything else is taken away
      this.took = await this.time();
    }
    while (this.took > BUDGET * 1.4 && this.name !== "light") {
      await this.to(ORDER[ORDER.indexOf(this.name) + 1]);
      this.took = await this.time();
    }
    // still too slow: fewer pixels while something moves (at rest the picture is as sharp as ever). Only a card that is too slow even then gets the still picture
    const less = Math.min(1, Math.max(0.65, Math.sqrt(BUDGET / this.took)));
    if (this.took * less * less > 45) {
      await this.to("still");
      return;
    }
    this.stage.ratio = this.stage.most * less;
    this.later();
  }
  // the graphics were taken away and are back: old questions to the card are void
  renew() {
    this.clock = this.ask = this.timing = null;
    this.clock = this.stage.gl.getContext().getExtension("EXT_disjoint_timer_query_webgl2");
  }
  // the programs for the other half of the day are translated in a quiet moment (main.js, Quiet), so that the switch finds them ready
  later() {
    this.clock ??= this.stage.gl.getContext().getExtension("EXT_disjoint_timer_query_webgl2");
    this.quiet?.add(async () => {
      const { cache } = this;
      for (const [i, s] of cache.of.entries()) await this.stage.gl.compileAsync(s, cache.camera).then(() => (cache.ready[i] = true)).catch(() => {});
    });
  }
  // Every picture while something moves: gap is the time since the last one. A slow picture only counts if the card is the reason: every twelfth picture it is asked how long it worked.
  watch(gap) {
    if (this.asked || this.busy || this.stage.weak || gap > 250) return;
    const g = this.stage.gl.getContext(),
      x = this.clock;
    if (this.ask && g.getQueryParameter(this.ask, g.QUERY_RESULT_AVAILABLE)) {
      if (!g.getParameter(x.GPU_DISJOINT_EXT)) this.works = g.getQueryParameter(this.ask, g.QUERY_RESULT) / 1e6;
      g.deleteQuery(this.ask);
      this.ask = null;
    }
    this.seen++;
    if (gap > 21) this.slow++;
    if (this.seen < 40) return;
    const share = this.slow / this.seen;
    this.seen = this.slow = 0;
    if (share < 0.35 || (this.works !== undefined && this.works < BUDGET * 0.8)) return;
    const st = this.stage,
      least = innerWidth < 600 ? 1.5 : 1;
    if (st.ratio > least + 0.05) st.ratio = Math.max(least, st.ratio * 0.8);
    else {
      const next = ORDER[ORDER.indexOf(this.name) + 1];
      if (next !== "still") this.to(next);
      else if (st.ratio > 0.7) st.ratio *= 0.85;
    } // never to the still picture while somebody is playing
  }
  // round one picture: the question to the card
  begin() {
    const x = this.clock;
    if (!x || this.asked || this.ask || this.timing || (this.count = (this.count || 0) + 1) % 12) return;
    const g = this.stage.gl.getContext();
    this.timing = g.createQuery();
    g.beginQuery(x.TIME_ELAPSED_EXT, this.timing);
  }
  end() {
    if (!this.timing) return;
    this.stage.gl.getContext().endQuery(this.clock.TIME_ELAPSED_EXT);
    this.ask = this.timing;
    this.timing = null;
  }
  // Another step: its programs are translated beside the running picture, then everything changes at once.
  async to(name) {
    if (name === this.name || this.busy) return;
    this.busy = true;
    this.name = name;
    try {
      sessionStorage.setItem(KEY, name);
    } catch {
      /* as above */
    }
    if (!STEPS[name].live) {
      document.documentElement.dataset.quality = name;
      this.busy = false;
      this.onStill?.();
      return;
    }
    this.open(this.light);
    await this.onChange();
    for (const o of this.old) o?.dispose();
    this.busy = false;
  }
}
export { THREE };
