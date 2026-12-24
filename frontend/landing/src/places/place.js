// What a place of the page is. The director (../director.js) asks one place at a time "how does the picture look now?" and writes the answer to view, light, colours and furniture.
// A place never writes them itself: that is why two of them can never fight. Everything below has a plain default, so a place only writes what is special about it.
//
// The answer, a "look":
//   view    from where we look: { t, yaw, pitch, fov, s, cx, cy }  (views.js, stage.js)
//   light   only what differs from an ordinary moment (PLAIN in three/light.js): t hour, shutter, slats, slat, lamp, street, car, sill, wall, skirting, screen, moment
//   mood    null: the visitor's own theme. Or { night 0..1, page [r, g, b], ink 0|1, rocker true|false }: a state of this place on top of it, gone as soon as the place has no say any more
//   set     what stands round the shelf, each 0..1: { counter, lamp, camera, cooler }  (../furniture.js; lamp follows counter), and pieces a place has added: furniture.add(name, ...)
//   scene   another scene in place of the shop (the kitchen of How it works), or nothing
export class Place {
  // The module exports its class as default, and may export still({ route, theme }) for pages without a live shelf
  static id = "";
  // page: stage, light, theme, quality, shop, reader, furniture, route, quiet, views, kit, glow, onReading, say(text), director
  constructor(page) {
    this.page = page;
    for (const k of ["stage", "light", "theme", "shop", "reader", "furniture", "route"]) this[k] = page[k];
  }
  get id() { return this.constructor.id; }
  // the views of this window: shelf, people; finder: the place of the camera's photo
  get views() { return this.page.views; }
  // less movement is asked for: finished pictures, no travelling
  get calm() { return this.shop.calm; }
  get narrow() { return this.shop.layout.narrow; }
  // has it the say?
  get here() { return this.page.director.lead === this; }
  // the height of the window; on a telephone the one the page is laid out for: its browser's bars come and go while one scrolls, and no place may begin or end because of that (index.html, head)
  get high() { return (this.narrow && window.__high) || innerHeight; }
  // where an element begins on the page
  y(e) { return e.getBoundingClientRect().top + scrollY; }

  // ---- where it is
  // for every new window size (resized: true) and whenever the page has grown
  measure(/* resized */) {}
  // scrollY from which on it is meant. A place that takes over before its section says so here
  begins() { return 0; }
  // { name: scrollY } of the pictures worth looking at, for the scripts that check this page
  spots() { return {}; }

  // ---- what it needs
  // names from assets/packs/. Fetched in quiet moments, or at once when somebody is faster
  packs = [];
  // its things, once per arrangement of the shelf (wide, narrow). Until then "built" is false, and step, look and draw have to do without them
  async build(/* kit, world, ...packs */) {}
  // things (Object3D) or functions that are drawn once, unseen, in a quiet moment: the first drawing of anything new takes Chrome 0.1 to 0.2 s
  tryouts() { return []; }
  // the shelf is arranged anew: let go of pictures and elements of its own. What hangs in the world goes with the world
  drop() {}
  // another step of quality: materials from three/materials.js have to be made again (furniture and goods do it themselves)
  redress() {}
  // the graphics were away and are back: whatever was drawn into a picture of its own is empty now. Make it anew; do not dispose of the old one
  renew() {}
  // between two pieces of work in build() (7 ms each at most): gives the browser a turn and waits for a quiet moment, unless somebody is here already
  breathe() { return this.page.quiet.turn(() => this.page.director.goal === this); }

  // ---- how one comes and goes
  // other: id of the other place; coming: true towards this place, false away from it. The place one leaves is asked first, then the one one goes to.
  //   null                               a flight between the two views
  //   { by: "flight", ms, ease, parts }  the same with numbers of its own; parts: { counter: [from, to] of the way, ... }
  //   { by: "fade", ms, ride, push }     a cross-fade; ride: the old picture leaves with the page as it is scrolled; push: one goes into the old picture while it fades (stage.js, melt)
  //   { by: "own" }                      the place moves by itself. Coming: it has the say at once and starts from director.now, the look of this moment. Going: depart(other) is called, and it keeps
  //                                      the say as long as keeps(other) is true; when that is over, its look has to be the one of the other place
  // The visitor may turn round in the middle of any way: then enter(...) is called again; start from where you are. With less movement every way is a short fade, whatever is answered here.
  way(/* other, coming */) { return null; }
  depart(/* other */) {}
  keeps(/* other */) { return false; }
  // how far its own way is, 0..1; 1 at rest
  progress() { return 1; }
  // it has the say from now on (from: id or null, how: the way, null when somebody has turned round)
  enter(/* from, how */) {}
  // it has it no more: nothing it has drawn over the picture may stay
  leave(/* to */) {}

  // ---- every picture, only while it has the say. dt in seconds (can be 0), now in ms, one clock for everything
  // before the goods take their places. true: something still moves
  step(/* dt, now */) { return false; }
  look(/* dt, now */) { return { view: this.views.shelf }; }
  // after view and light are set: what it draws over the picture itself. true: something still moves
  draw(/* dt, now */) { return false; }
  // somebody presses the wall switch. true: this place has answered, the theme stays as it is
  flip() { return false; }
}

// A place whose code has not come yet: it only knows where its section begins. It never has the say; the one before keeps it until the real one is there (director.js, fetch)
export class Unborn extends Place {
  constructor(page, { id, section }) {
    super(page);
    Object.defineProperty(this, "id", { value: id });
    this.el = section && document.querySelector(section);
    this.unborn = true;
  }
  begins() { return this.el ? this.y(this.el) - innerHeight * 0.45 : Infinity; }
}

// ---- helpers for looks
export const NOTHING = { counter: 0, lamp: 0, camera: 0, cooler: 0 };
// when each piece of the furniture comes on a flight (0..1), and when it goes
export const PARTS = { counter: [0.1, 0.8], lamp: [0.1, 0.8], camera: [0, 0.3], cooler: [0, 0.35] };
