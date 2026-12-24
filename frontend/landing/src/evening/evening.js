// The closing of the page as numbers: what the scroll and the clock do with the light, the shutter and the view.
// No dependencies; the same file runs in the page (places/closing.js) and gave the studies in Blender every frame.
//
//   const c = new Closing();
//   each frame:  moving = c.step(dt, q, { night, dark, calm, here, car });      dt in seconds
//     q      the scroll: 0 where the closing is pinned, END at the end of the page; below FLY_AT it is still "People in the picture"
//     night  how far the visitor's own theme has turned, 0 day .. 1 night (true and false will do); dark: where it is going, if that is not the same
//     calm   less movement is asked for: six finished pictures (CALM), nothing between them, one after the other however fast somebody scrolls; turns(q, dt) says beforehand that the next step brings another one
//     here   this place is meant (left out: q says it)        rough: a weak machine: no car passes, and the page's colour goes in steps of two (every new one costs the whole page a new coat)
//   then read:   c.view    0 people .. 1 the closing's own view (eased)
//                c.room    0 day .. 1 night: page colour, room light           c.keep    strength of the sun, times its power of that hour
//                c.shutter 1 up .. 0 down (its spring)                         c.lamp, c.street, c.car, c.beam   as in shop-light.js (beam: times the car's power)
//                c.page    the page colour [r, g, b]                           c.ink     0 dark words .. 1 pale words: a switch of 0.16 s, never half way at rest. Not a mixture of two colours (it would pass
//                                                                              through the colour of the page and the words would blink), but an edge that runs down over the letters
//                c.frame   0..1 the orange outline snaps round `Log in`: corners first, closed at 0.56, quiet at 1 (0.16 s, as every mark of the site)
//                c.rocker  the wall switch in the corner of the page shows "on"            c.mine   that switch is the shelf lamp's now
//   c.flip()     somebody presses that switch. true: it was dark here and the strip lamp answers (the theme stays); false: not our business, the page changes its theme
//   c.finish(q, o)  the finished picture of this place at once: somebody comes back, reloads, jumps
// The scroll moves only the shutter (and with it the light of the room). Everything after it has touched the sill runs by the clock, once,
// and turns round at once when somebody scrolls up. At rest every state is a finished picture.
// By night there is no sun to cut: the lamp goes out as soon as the pull begins, and the shutter cuts the street light (and the light of one passing car, while there was one: CARS).
// Two things it can do and the page leaves out ({ lampShow: true, carried: true }): the lamp over the shelf goes on and off by itself after the shutter has landed, and the telephone is carried in.
// Nobody could say why the lamp does that, and no hand carries the telephone.

export const FLY_AT = -0.55, SHUT_FROM = 0.05, SHUT_TO = 1.05, END = 1.15;   // places of the scroll
export const FLY = 0.9, SETTLE = 0.8;                                        // s: the flight to the closing's view; (carried) the telephone is set down
export const HIGH = 0.38;                                                    // above this the lower edge of the shutter throws no shade into this view
export const DUSK = 0.72;                                                    // room light when the shutter has just touched the sill
// Less movement: the evening in finished pictures, each of them a place where the moving one could stand still, too: [how far the shutter is down, how far the dark after it has come]. Their room light: 0, 0.16, 0.34, 0.54, 0.78, 1.
// So no step changes the page by more than 48 of 255 (from afternoon to night in one it was 212; five pictures would need 58), and the words turn between the third and the fourth, where either ink can be read. PAUSE: s for each, a melt long
export const CALM = [[0, 0], [0.17, 0], [0.414, 0], [0.713, 0], [1, 0.3], [1, 1]], PAUSE = 0.18;

// The closing's own view for a window of W x H, in the numbers of the page's cameras (t target, s pixels per 100 mm, yaw, pitch, far, cx, cy: where the target lies in the window).
// The telephone is the largest thing in the picture. Wide: the window's upper edge always cuts the red cans just below "Hot & Spicy", so that no brand name stands beside `Log in`; a higher window shows more of the counter.
// Narrow: the picture fills the window, the words stand under it; the telephone stands right beside the lane that has run out. words: where they begin (pixels from the top): the foot of the telephone and the light before it stay above them.
export const doorView = (W, H, narrow = false, words = Infinity) => {
  if (narrow) {
    const s = Math.min(0.551 * W, 0.2548 * H);
    return { t: [-2.45, -0.05, 2.0], s, yaw: -9, pitch: 22, far: 13, cx: 0.528 * W, cy: Math.min(1.58 * s, words - 0.86 * s - 0.3 * s) };
  }
  const s = Math.min(0.1855 * W, 0.3493 * H);
  return { t: [-4.5, -0.3, 1.6], s, yaw: -8, pitch: 22, far: 15, cx: 0.684 * W, cy: 1.43 * s };
};
export const WINDOW_Z = { wide: 4.8, narrow: 5.6 };                          // where the shop window stands for this view (z of the middle of its sill's light on the counter), so that the last sun rakes the goods
const DAY = [228, 233, 231], BLUE = [106, 124, 148], NIGHT = [16, 27, 47];   // the page colour: by day, in the blue hour half way, at night
const hue = (x) => DAY.map((d, i) => mix(d, NIGHT[i], x) + (BLUE[i] - (d + NIGHT[i]) / 2) * 4 * x * (1 - x));
export const pageAt = (x) => hue(x).map(Math.round);
export const STREET = 4, CAR = 3.4;                                          // street light and passing car in the dark, times what they are elsewhere on the page (eyes that got used to it)
const SUN = 0.85, SPRING = { k: 150, c: 23 };                                // what is left of the late sun's power; a heavy thing pulled by hand

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
export const mix = (a, b, t) => a + (b - a) * t;
export const flyIn = (x) => { const s = smooth(x); return 0.2 * s + 0.8 * (1 - Math.pow(1 - s, 1.6)); }; // for a flight that comes nearer: things grow on the way, so a plain ease would brake hard at the end
export const keys = (list, t) => {
  if (t <= list[0][0]) return list[0][1];
  for (let i = 1; i < list.length; i++) if (t < list[i][0]) return mix(list[i - 1][1], list[i][1], (t - list[i - 1][0]) / (list[i][0] - list[i - 1][0]));
  return list.at(-1)[1];
};

// The strip lamp. On: the same tube as in the opening (opening/opening.js, TIMES.tube): it catches twice, burns at 60 % after 0.36 s and is warm after 0.9 s.
// Off: gone in 40 ms, a last glow for half a second.
export const ON = [[0, 0], [0.03, 0.34], [0.085, 0.3], [0.1, 0.03], [0.175, 0.03], [0.185, 0.55], [0.245, 0.5], [0.262, 0.06], [0.345, 0.06], [0.36, 0.6], [0.9, 1]];
export const OFF = [[0, 1], [0.04, 0.12], [0.2, 0.05], [0.55, 0]];
// However fast somebody presses the switch: a tube that was switched on less than WARM ago does not catch again, it only swells and fades, SLOW from dark to bright, and it answers no more often than every REST. No more than three flashes a second (s)
const WARM = 1, SLOW = 0.35, REST = 0.17, CAUGHT = 0.62;

// After the shutter has touched the sill (s). day: the last lines of sun go, then only the telephone shines. (lampOn, lampOff, frame: with the lamp between them, if lampShow)
export const AFTER = { dark: 0.5, back: 0.35, lampOn: 0.45, lampOff: 1.8, eyes: 0.9, frame: 2.45, frameSoon: 0.7, streetSoon: 0.3 };
export const CARS = false;                                                   // no car passes: right after the strip lamp had gone out its light lay on the counter for more than a second, and people took that for a fault
export const DRIVE = { from: 0.25, time: 1.7 };                              // (with CARS) night: the car comes when a quarter of the shutter's way is done; once in a visit

// (Only if carried.) The telephone comes from the visitor's side, from below the edge of the window: held nearly flat, then upright; its foot touches the counter at 0.50 s,
// it tips back against the shelf (gravity: the angle grows with the square of the time) and rocks once. p in seconds.
//   up, out, side: how far it still is from its place, in units of the page (100 mm); lean: how far it leans back, 22 degrees at rest
export function phoneAt(p) {
  const a = 1 - Math.pow(1 - clamp(p / 0.5), 2.4), tip = clamp((p - 0.5) / 0.17), rock = clamp((p - 0.67) / 0.13), h = 1 - a;
  return { up: 1.5 * h, out: 7.5 * h, side: -0.7 * h, lean: mix(9, 22, tip * tip) + 46 * Math.pow(h, 1.4) - 1.4 * Math.sin(Math.PI * rock), here: p > 0 };
}

export class Closing {
  constructor({ lampShow = false, carried = false } = {}) {
    Object.assign(this, { lampShow, carried, T: 0, P: carried ? 0 : SETTLE, u: 1, v: 0, shut: false, first: false, e: 0, dark: 0, seen: false, pale: false, ink: 0 });
    Object.assign(this, { lampIs: true, lampT: 9, eyes: 0, drive: 0, hand: null, handT: 9, litT: 9, level: 0, lit: 0, at: 0, pause: 0 });
    this.tube = null; // what the lamp itself does of what the hand wants
    this.read(0, false);
  }
  // the switch in the corner is the shelf lamp's as soon as the outline stands round `Log in`
  get mine() { return this.hand !== null || (this.shut && this.frame > 0); }
  flip() {
    if (!this.mine) return false;
    this.hand = !this.hand;
    return true;
  }
  way(q) { return clamp((q - SHUT_FROM) / (SHUT_TO - SHUT_FROM)); }
  // which of the finished pictures this place of the scroll means; whether the next one comes now
  picture(q) { return Math.round(this.way(q) * (CALM.length - 1)); }
  turns(q, dt = 0) { return this.picture(q) !== this.at && this.pause - dt <= 0; }
  step(dt, q, { night = 0, dark = night >= 0.5, calm = false, here = q >= FLY_AT, rough = false, leap = false } = {}) {
    const x = Number(night), way = this.way(q);
    this.rough = rough;
    if (!calm || leap) this.at = this.picture(q);
    if (calm) {
      const next = this.turns(q, dt);
      this.pause = next || leap ? PAUSE : Math.max(0, this.pause - dt);
      if (next) this.at += Math.sign(this.picture(q) - this.at);
      const { at } = this, [down, gone] = CALM[at], shut = gone === 1;
      if (!here || this.T < 1 || this.shut !== shut) Object.assign(this, { e: shut ? 9 : 0, lampT: 9 });
      Object.assign(this, { T: here ? 1 : 0, P: SETTLE, u: HIGH * (1 - down), v: 0, shut, dark: gone, first: false, seen: true, lampIs: !at, eyes: at ? 1 : 0, drive: 9, lit: 0 });
      return this.close(dt, x, dark, calm) || at !== this.picture(q);
    }
    // the view: a clock that can be turned round
    this.T = clamp(this.T + (here ? dt : -dt) / FLY);
    if (this.carried && (this.T > 0.42 || !here)) this.P = clamp(this.P + (here ? dt : -dt * 1.6), 0, SETTLE);
    // the shutter: pulled by the scroll, heavy, and it stops at the sill with one small jump
    // (leaving: it is let go softly. Pulled up at once, the page's last blue went in one picture when somebody flicked back up)
    const goal = mix(1, HIGH * (1 - way), smooth(here ? this.T * 1.3 : (this.T - 0.6) / 0.4)), n = Math.ceil(dt / 0.004);
    for (let i = 0; i < n; i++) {
      const h = dt / n;
      this.v += (SPRING.k * (goal - this.u) - SPRING.c * this.v) * h;
      this.u += this.v * h;
      if (this.u < 0) { this.u = 0; this.v = Math.abs(this.v) > 0.05 ? -this.v * 0.16 : 0; }
    }
    // shut: from here on the clock
    const shut = goal <= 0.001 && this.u < 0.004;
    if (shut && !this.shut) { this.e = 0; this.first = this.lampShow && !this.seen; }
    if (shut) this.shut = true; else if (goal > 0.001) this.shut = false;
    if (this.shut) { this.e += dt; this.dark = clamp(this.dark + dt / AFTER.dark); if (this.e > this.over) this.seen = true; }
    else this.dark = clamp(this.dark - dt / AFTER.back);
    // night: the lamp is a switch, thrown by the first pull; then the eyes get used to the dark; one car. (By day these clocks run along unseen: whoever turns the light in the middle finds the night as it would be)
    const on = way <= 0;
    if (on !== this.lampIs) { this.lampIs = on; this.lampT = 0; }
    this.lampT += dt;
    this.eyes = clamp(this.eyes + (on ? -dt / 0.3 : dt / AFTER.eyes));
    if (rough || !CARS) this.drive = DRIVE.time;
    else if (((x > 0.5 && way > DRIVE.from && !this.shut) || this.drive > 0) && this.drive < DRIVE.time) this.drive += dt; // once it has come it drives on, whatever happens to the light
    const more = this.close(dt, x, dark), done = (v, a, b) => v <= a || v >= b;
    return more || !(done(this.T, 0, 1) && done(this.P, 0, SETTLE) && Math.abs(goal - this.u) < 0.0005 && Math.abs(this.v) < 0.004 && (this.shut ? this.e > this.over : this.dark === 0)
      && (x === 0 || (this.lampT > 1 && done(this.eyes, 0, 1))) && done(this.drive, 0, DRIVE.time));
  }
  // when everything after the touch of the sill is over
  get over() { return this.first ? AFTER.lampOff + AFTER.eyes + 0.05 : AFTER.streetSoon + AFTER.eyes + 0.05; }
  // the visitor's own hand on the lamp, the numbers of this moment, the words
  close(dt, x, dark, calm = false) {
    this.handT += dt;
    this.litT += dt;
    if (!this.shut) {
      // somebody scrolls up: what the hand has lit goes out like a tube, and is forgotten
      this.hand = null;
      if (this.tube) { this.tube = false; this.handT = 0; this.from = this.level; }
      if (this.tube === false) this.level = calm ? 0 : this.from * keys(OFF, this.handT);
      if (!(this.level > 0)) this.tube = null;
    }
    if (this.hand !== null && this.hand !== this.tube && (this.tube === null || calm || (this.handT > REST && (!this.hand || this.soft || this.litT > CAUGHT)))) {
      this.soft = this.litT < WARM;
      this.tube = this.hand;
      this.handT = 0;
      if (this.tube) this.litT = 0;
    }
    if (this.tube === null) this.level = 0;
    else if (!this.shut) void 0;
    else if (calm) this.level = this.tube ? 1 : 0;
    else if (this.soft) this.level = clamp(this.level + (this.tube ? dt : -dt) / SLOW);
    else this.level = keys(this.tube ? ON : OFF, this.handT);
    this.read(x, dark);
    this.ink = calm ? (this.pale ? 1 : 0) : clamp(this.ink + (this.pale ? dt : -dt) / 0.16);
    return !calm && ((this.hand !== null && (this.handT < 1 || this.hand !== this.tube)) || (this.hand === null && this.tube !== null) || (this.ink > 0 && this.ink < 1));
  }
  // Two sets of numbers, one for each light of the visitor, mixed by his switch: turning it in the middle of the closing is a turn of 0.7 s like everywhere, and the shutter stays where it is
  read(x, dark) {
    const e = this.shut ? this.e : -1, k = clamp(1 - this.u / HIGH), { first } = this, after = first ? AFTER.lampOff : AFTER.streetSoon;
    this.view = flyIn(this.T); this.phone = phoneAt(this.carried ? this.P : 9); this.shutter = this.u; this.sun = mix(0.85, 1, this.view);
    const d = smooth(this.dark);
    const exact = mix(DUSK * Math.pow(k, 0.85) * this.view, 1, d), room = this.rough ? Math.round(exact * 100) / 100 : exact;
    const keep = SUN * (1 - smooth(this.dark * 2)) + (1 - this.view) * (1 - SUN); // the last lines of sun are gone before the room is dark enough for the street light
    const lampDay = this.shut && first ? (e < AFTER.lampOff ? keys(ON, e - AFTER.lampOn) : keys(OFF, e - AFTER.lampOff)) : 0;
    this.lit = this.shut ? STREET * mix(0.3, 1, smooth((e - after) / AFTER.eyes)) : this.dark > 0 ? this.lit : 0; // on the way up it goes with the dark, not at once
    const lampNight = this.lampIs ? keys(ON, this.lampT) : keys(OFF, this.lampT), street = mix(1, STREET, smooth(this.eyes));
    this.frame = clamp((e - (first ? AFTER.frame : AFTER.frameSoon)) / 0.16);
    this.room = mix(room, 1, x);
    this.keep = keep * (1 - smooth((this.room - room) / Math.max(0.01, 0.84 - room))); // the sun has to be gone where the street light begins (0.86)
    this.lamp = this.tube === null ? mix(lampDay, lampNight, x) : this.level;
    this.street = mix(this.lit, street, x);
    const c = this.drive / DRIVE.time;
    this.car = x > 0 && c > 0 && c < 1 ? c : -1;
    this.beam = CAR * x;
    this.rocker = this.hand ?? (!dark && !(this.shut && e > after));
    this.page = x > 0 ? hue(room).map((v, i) => Math.round(mix(v, NIGHT[i], x))) : pageAt(room);
    this.pale = this.pale ? this.room > INK.back : this.room > INK.to; // a switch with a little play
  }
  // Nobody is here any more: as before the first visit, but the car has passed and the lamp has shown once
  rest() {
    Object.assign(this, { T: 0, P: this.carried ? 0 : SETTLE, u: 1, v: 0, shut: false, first: false, e: 0, dark: 0, pale: false, ink: 0, lampIs: true, lampT: 9, eyes: 0, hand: null, tube: null, handT: 9, litT: 9, level: 0, lit: 0, at: 0, pause: 0 });
    if (this.drive > 0) this.drive = DRIVE.time;
    this.read(0, false);
  }
  // The finished picture for this place of the scroll, at once
  finish(q, o = {}) {
    const way = this.way(q), shut = way >= 1;
    Object.assign(this, { T: 1, P: SETTLE, u: HIGH * (1 - way), v: 0, shut, first: false, seen: this.seen || shut, e: shut ? 9 : 0, dark: shut ? 1 : 0, lampIs: way <= 0, lampT: 9, eyes: way <= 0 ? 0 : 1, drive: way > DRIVE.from ? DRIVE.time : this.drive, hand: null, tube: null, handT: 9, litT: 9 });
    this.step(0, q, { ...o, here: true, leap: true });
    this.ink = this.pale ? 1 : 0;
  }
}

// The words of the closing on the page of this moment. Half way between day and night the page's own two inks reach only 3.4 to 1; there they go to black and white, and with the turn at the right place
// (where both are equally far) small words have 4.5 to 1 wherever one stops. x: c.room
export const INK = { to: 0.53, back: 0.518, dark: [23, 34, 44], pale: [233, 239, 245] };
export const inks = (x) => {
  const k = clamp(1 - Math.abs(clamp(x) - 0.525) / 0.3);
  return [INK.dark.map((v) => Math.round(v * (1 - k))), INK.pale.map((v) => Math.round(mix(v, 255, k)))];
};

// The door: from the closing (or the first screen) into the log in page. t in seconds after the press; typing works from the first moment, going back turns it round.
//   One rule for both ways in: the button that was pressed becomes the button of the form. It goes to its place there and the fields open above it.
export const DOOR = { view: [0, 0.85], button: [0, 0.44], out: [0, 0.12], title: [0.1, 0.26], fields: [[0.16, 0.4], [0.24, 0.48]], rest: [0.36, 0.5], phone: 0.12, shutter: 0.45, length: 0.85 };
export const ease = (x) => { x = clamp(x); return 1 - Math.pow(1 - x, 3.2); }; // the system: fast off, straight, no overshoot
export const part = ([a, b], t) => clamp((t - a) / (b - a));
