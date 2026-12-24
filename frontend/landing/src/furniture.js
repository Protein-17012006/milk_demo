// What stands and hangs round the shelf further down the page, shared by all places there: the counter as a piece of furniture with wall and floor, the strip lamp, the shop's camera,
// the cooler. It comes in the pack "later", in a quiet moment after the first screen or at once when somebody is faster. A place says how much of each is there ("set" in its look); only the director calls show().
import { U } from "./three/light.js";
import { buildCamera, buildCooler, buildCounter, buildLamp, counterOf } from "./three/room.js";
import { NOTHING, PARTS } from "./places/place.js";

export class Furniture {
  constructor(page) {
    this.page = page;
    this.shop = page.shop;
    this.stage = page.stage;
    this.names = Object.keys(NOTHING);
    this.own = [...this.names];
    this.parts = {};
    this.shown = { ...NOTHING };
    this.strong = Object.fromEntries(this.names.map((n) => [n, { value: 0 }])); // how strongly each is drawn: the materials read these numbers
  }
  // a new arrangement of the shelf: nothing is there yet
  attach() {
    const c = counterOf(this.shop.layout);
    U.uTop.value.set(c.x0 + 0.06, c.z0 + 0.06, c.x1 - 0.06, c.z1 - 0.06);
    this.parts = {};
    this.making = null;
    this.high = undefined;
  }
  build() {
    return (this.making ??= (async () => {
      const { shop, stage, strong } = this,
        { kit, world, layout: L } = shop;
      await kit.later();
      if (shop.world !== world) return;
      const parts = {
        counter: buildCounter(L, kit, strong.counter),
        camera: buildCamera(kit, strong.camera),
        lamp: buildLamp(kit, strong.lamp),
        ...(kit.cooler ? { cooler: buildCooler(kit.cooler, strong.cooler) } : {}),
      };
      await Promise.all(Object.values(parts).map((o) => stage.gl.compileAsync(o, stage.camera, stage.scene)));
      if (shop.world !== world) return;
      Object.assign(this.parts, parts);
      world.add(...Object.values(parts));
      this.fresh = true;
      this.show(this.shown);
      stage.draw = true;
      stage.wake();
    })().catch((e) => {
      this.making = null;
      throw e;
    }));
  }
  // another step of quality: the same things with new materials
  redress() {
    if (!this.making) return;
    for (const n of this.own) {
      this.parts[n]?.removeFromParent();
      delete this.parts[n];
    }
    this.high = undefined;
    this.making = null;
    this.build().catch(() => {});
  }
  // A piece of a place that has to outlast its say, because it goes away during the flight to the next one (the near wall of People in the picture). From then on every "set" knows its name. show: the { value } its material
  // reads as strength; when: [from, to] of a flight in which it comes and goes. Call it in build(); the piece hangs in the world as always
  add(name, object, show = { value: 0 }, when = [0, 0.8]) {
    if (!(name in NOTHING)) {
      NOTHING[name] = 0;
      PARTS[name] = when;
      this.names.push(name);
    }
    show.value = this.shown[name] ??= 0;
    this.strong[name] = show;
    this.parts[name] = object;
    this.fresh = true;
  }
  // returns whether anything is different now
  show(set) {
    let changed = !!this.fresh;
    this.fresh = false;
    for (const n of this.names)
      if (this.strong[n].value !== (set[n] ?? 0)) {
        this.strong[n].value = set[n] ?? 0;
        changed = true;
      }
    this.shown = set;
    for (const [n, o] of Object.entries(this.parts)) o.visible = set[n] > (n === "lamp" ? 0.3 : 0.004);
    if (U.uEdge.value !== set.counter) {
      U.uEdge.value = set.counter;
      this.shop.stir = Math.max(this.shop.stir, 2);
    }
    return changed; // the light on the goods knows where the counter ends
  }
  // the small light on the shop's camera (1.6: as it always glows), and how much higher than its place the camera hangs
  led(v) {
    this.page.glow.x = v;
    this.stage.draw = true;
  }
  lift(up) {
    const c = this.parts.camera;
    if (!c) return;
    this.high ??= c.position.y;
    c.position.y = this.high + up;
    this.stage.draw = true;
  }
}
