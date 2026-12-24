// The shop you can touch: the hand (hand/hand.js) knows what is touched, how it moves and where it comes to rest; here its places are brought to the things in the picture.
import * as THREE from "three";
import { U } from "./three/light.js";
import { PRODUCTS } from "./products.js";
import { MATERIALS } from "./data.gen.js";
import { Goods } from "./three/goods.js";
import { buildShelf, buildTray, buildBox, Pushers } from "./three/props.js";
import { WITH_BOX } from "./config.mjs";
import { makeLayout } from "./layout.js";
import { Model } from "./model.js";
import { Hand } from "./hand/hand.js";
import * as D from "./scan/signs.js";

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z),
  FOOT = V(),
  PI = Math.PI,
  FIRST = { t: [0, 0.6, 0], yaw: 13, pitch: 35, fov: 20, s: 90, cx: 900, cy: 470 }; // FIRST: until the window has been measured

// A finger is wider than a carton on the phone (35 px): where it meets nothing, it means the product in whose place on the shelf it came down. A pointer has to meet the thing itself.
class Fingers extends Hand {
  press(x, y, touch = false) {
    if (super.press(x, y, touch) || !touch) return !!this.down;
    const f = this.meant(x, y);
    if (!f) return false;
    this.down = { x, y, f, touch };
    return true;
  }
  meant(x, y) {
    const { o, d } = this.eye.ray(x, y),
      L = this.layout,
      t = (L.deep - o[2]) / d[2],
      px = o[0] + d[0] * t,
      py = o[1] + d[1] * t,
      k = L.zones.findIndex((z) => px >= z.x0 && px < z.x1);
    if (k < 0 || this.box.covers === k) return null;
    const u = this.next(k);
    return u && py > -0.5 && py < u.size.h + 0.6 ? u : null; // from the paper ticket up to a little above the goods
  }
}

export class Shop {
  constructor(stage) {
    this.stage = stage;
    this.calm = false;
    this.onTouch = () => {};
    this.onChange = () => {};
  }

  // kit: shapes, pictures and materials for this arrangement (three/assets.js); shade: the shadow picture; cache: the soft light
  build(narrow, kit, shade, cache) {
    if (this.world) this.stage.scene.remove(this.world);
    this.kit = kit;
    this.shade = shade;
    this.cache = cache;
    this.opening = null;
    const L = (this.layout = makeLayout(narrow, PRODUCTS)),
      model = (this.model = new Model(PRODUCTS, L));
    let seed = narrow ? 5 : 11;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) * 2 - 1;
    // small irregularities: nothing stands quite straight; the fronts of the cans look at us (the same numbers as in the 3D model, so its shelf is this one)
    const stand = model.units.map((u) => {
      const { lane, row } = u.first,
        at = L.spot(L.zones[u.product], lane, row),
        loose = u.kind === "tin" ? 0.5 : 1,
        jx = rnd() * 0.012 * loose,
        jz = rnd() * 0.02 * loose,
        turn = u.kind === "can" ? 0.2 + rnd() * 0.17 : rnd() * (u.kind === "tin" ? 0.012 : 0.045);
      u.p = V();
      u.q = new THREE.Quaternion();
      return { product: u.product, kind: u.kind, lane, row, at, p: [at[0] + jx, 0, at[2] + jz], q: [0, Math.sin(turn / 2), 0, Math.cos(turn / 2)] };
    });
    this.hand = new Fingers({ layout: L, units: stand, view: FIRST, size: [1536, 816] });
    this.hand.calm = this.calm;
    this.hand.on = (what, data) => this.told(what, data);
    model.bind(this.hand);
    this.goods = new Goods(PRODUCTS, model.units, kit);
    this.pushers = new Pushers(L, kit);
    this.world = new THREE.Group();
    this.shelf = buildShelf(kit);
    this.tray = buildTray(L, kit);
    this.box = buildBox(L, kit);
    this.box.visible = WITH_BOX;
    // the counter: flat, and the page itself where nothing happens; only as large as light and shade can reach
    const plane = new THREE.PlaneGeometry(60, 44);
    plane.rotateX(-PI / 2);
    plane.userData.size = 1;
    const at = plane.attributes.position.array;
    plane.setAttribute(
      "position",
      new THREE.BufferAttribute(
        Float32Array.from({ length: 16 }, (_, i) => (i % 4 === 3 ? 1 : at[Math.floor(i / 4) * 3 + (i % 4)])),
        4,
      ),
    );
    plane.setAttribute(
      "normal",
      new THREE.BufferAttribute(
        Float32Array.from({ length: 16 }, (_, i) => (i % 4 === 1 ? 1 : 0)),
        4,
      ),
    );
    this.floor = new THREE.Mesh(plane, kit.page);
    this.floor.position.set(6, L.floor, -4);
    this.floor.renderOrder = 6;
    this.floor.frustumCulled = false;
    this.world.add(this.floor, this.shelf, this.tray, this.box, this.pushers.group, this.goods.group);
    this.stage.scene.add(this.world);
    this.findTickets();
    U.uReadFront.value = L.board.z + L.board.d / 2 + 0.3;
    U.uBoard.value.set(L.board.w / 2, L.board.z, L.board.d / 2, 0.78);
    this.dress();
    this.pose(0);
    this.was = true;
    this.stir = 9;
  }
  // The step of quality has changed: new materials and programs on the same things.
  redress(kit, shade, cache) {
    this.kit = kit;
    this.shade = shade;
    this.cache = cache;
    const P = kit.prints;
    for (const m of this.goods.meshes) {
      const u = this.model.units.find((i) => i.mesh === m);
      m.material = P[PRODUCTS[u.product].id];
    }
    for (const c of this.goods.caps) c.material = kit.cap;
    const [a, b] = this.shelf.children;
    a.material = kit.fixed;
    b.material = kit.clear;
    this.tray.children[0].material = kit.wire;
    this.box.children[0].material = kit.carton;
    this.pushers.kinds.forEach((m) => {
      m.material = kit.pusher;
    });
    this.pushers.group.children.at(-1).material = kit.fixed;
    this.floor.material = kit.page;
    this.dress();
    this.stir = 9;
    this.was = true;
  }
  // What throws a shadow. Without a shadow picture (light step) there is nothing to do.
  dress() {
    this.cache.bind();
    const s = this.shade;
    if (!s) return;
    s.bind();
    s.empty();
    for (const g of this.goods.stand) s.add(g, { many: true });
    for (const m of this.pushers.kinds) s.add(m.geometry, { many: true });
    const [shelf, clear] = this.shelf.children;
    s.add(shelf.geometry, { follow: shelf });
    s.add(this.tray.children[0].geometry, { follow: this.tray.children[0] });
    if (WITH_BOX) s.add(this.box.children[0].geometry, { follow: this.box.children[0] });
    // thin sheets have no back side: the panel with holes (part of the clear pieces) and the paper tickets are drawn from both sides, only their own triangles
    for (const [o, name] of [
      [clear, "SET_holes"],
      [shelf, "SET_ticket"],
    ]) {
      const g = o.geometry,
        mat = g.attributes.aMat,
        idx = g.index.array,
        m = MATERIALS.findIndex((q) => q.name === name),
        only = [];
      for (let k = 0; k < idx.length; k += 3) if (mat.getX(idx[k]) === m) only.push(idx[k], idx[k + 1], idx[k + 2]);
      if (only.length) {
        const h = new THREE.BufferGeometry();
        h.setAttribute("position", g.attributes.position);
        h.setIndex(only);
        h.userData = g.userData;
        s.add(h, { follow: o, side: THREE.DoubleSide });
      }
    }
  }

  // ---- what happens on the shelf. The hand tells: "touch" (what: take, back, all, box, grab, drop, turn), "land", "row", "empty", "thud", "uncover", "melt" (calm: the picture before melts into the one after), "rest"
  told(what, data) {
    if (what === "melt") {
      this.stage.melt();
      return;
    }
    this.was = true;
    this.stage.wake();
    this.onChange();
    if (what === "touch") this.onTouch({ grab: "take", drop: "take" }[data.what] || data.what, data.unit);
  }
  // The window has been measured: from here the hand looks, and these words are walls for what it carries.
  see(view, w, h, words) {
    this.hand.resize(view, [w, h], words);
  }
  setCalm(on) {
    this.calm = on;
    if (this.hand) this.hand.calm = on;
  }

  // the same actions for lists, buttons and scripts; u: a unit of the model
  take(product) {
    return this.hand.take(product);
  }
  back(product) {
    return this.hand.back(product);
  }
  act(u) {
    return this.hand.act(u.h);
  }
  allBack() {
    return this.hand.allBack();
  }
  moveBox(product) {
    return this.hand.cover(product);
  }
  stepBox() {
    return this.hand.stepBox();
  }
  point(product) {
    this.hand.show(product);
    this.stage.wake();
  } // the list points at a product (null: at nothing)
  find(x, y) {
    const f = this.hand.find(x, y);
    return f && f !== "box" ? this.model.units[f.id] : f;
  }
  get still() {
    return this.hand.quiet && !this.hand.busy;
  }

  // ---- every frame
  step(dt) {
    // two pictures can carry the same time stamp (Firefox with coarse clocks does that): no time has passed then, and the weights in the basket must not be asked to divide by it
    let more = dt > 0 ? this.hand.step(dt) : !this.still;
    if (this.opening) {
      this.opening.ms += dt * 1000;
      more = true;
    }
    if (!more && !this.was && !this.filling) return false; // nothing has moved: every place stands as it was written
    this.pose(dt);
    this.stage.draw = true;
    this.stir = 6;
    this.was = more;
    return more || this.filling;
  }
  // The shelf as it is once everything has come to rest: for a photo, and when it goes out of sight.
  settled(use) {
    this.hand.settle();
    this.pose(0);
    use?.();
  }
  pose(dt) {
    const { layout: L, hand } = this,
      b = hand.box,
      o = this.opening,
      f = o ? o.play.at(o.ms) : null;
    if (f) {
      o.now = f;
      if (!f.busy) this.opening = null;
    } // the opening is a film of places that ends exactly where the hand has them
    for (const u of this.model.units) {
      const h = u.h,
        s = f && (o.play.over === Infinity || h.where === "shelf") ? f.units[u.id] : h;
      u.q.set(...s.q);
      FOOT.set(0, -h.size.h / 2, 0).applyQuaternion(u.q);
      u.p.set(...s.c).add(FOOT);
      u.hidden = s === h ? h.hidden : s.alpha < 0.5;
    }
    const full = this.model.units.filter((u) => u.where === "shelf" && !(f && u.hidden)).length / this.model.units.length,
      e = dt ? 1 - Math.exp(-6 * dt) : 1;
    U.uFull.value += (full - U.uFull.value) * e;
    this.filling = Math.abs(full - U.uFull.value) > 0.003;
    if (!this.filling) U.uFull.value = full; // the shade of the shelf on the counter follows the goods a little later
    this.box.position.set(...b.c);
    this.box.quaternion.set(...b.q);
    this.box.scale.y = b.high;
    this.pushers.place(f && o.play.over === Infinity ? f.pushers : hand.pushers.map((l) => l.pusher));
    hand.tickets.forEach((t, k) => U.uTickets.value[k].set(L.zones[k].x, t.x));
    this.goods.update({ x: b.c[0], y: b.c[1], z: b.c[2], ...L.box });
  }

  // ---- for the marks: what the camera sees, in pixels of the picture (scan/signs.js)
  get eye() {
    const v = this.stage.view,
      h = this.stage.h;
    if (this.eyeOf !== v || this.eyeH !== h) {
      this.eyeOf = v;
      this.eyeH = h;
      this.sees = D.projector(v, h);
    }
    return this.sees;
  }
  boxOf(u) {
    return D.boxOf(u.kind, [u.p.x, u.p.y, u.p.z], 2 * Math.atan2(u.q.y, u.q.w), this.eye);
  }
  get cardboard() {
    const { w, h, d } = this.layout.box;
    return [this.hand.box.c, w, h, d, this.eye];
  }
  // an empty place: the block round its bare pushers; a covered one: the cardboard box
  blockOf(k) {
    const { board, zones } = this.layout;
    return this.model.covered === k ? D.boxOfBlock(...this.cardboard) : D.boxOfEmpty(zones[k], board.z + board.d / 2, this.eye);
  }
  // the paper tickets: their corners in the shop, asked once from the shelf itself, and where they lie in the picture
  findTickets() {
    const g = this.shelf.children[0].geometry,
      P = g.attributes.position,
      M = g.attributes.aMat,
      m = MATERIALS.findIndex((q) => q.name === "SET_ticket"),
      size = g.userData.size;
    this.paper = this.layout.zones.map(() => []);
    for (let i = 0; i < P.count; i++) {
      if (M.getX(i) !== m) continue;
      const x = P.getX(i) * size,
        k = this.layout.zones.findIndex((z) => Math.abs(z.x - x) < 0.5);
      if (k >= 0) this.paper[k].push([x, P.getY(i) * size, P.getZ(i) * size]);
    }
  }
  get tickets() {
    return this.paper.map((all) => {
      let a = 9e9,
        b = 9e9,
        c = -9e9,
        d = -9e9;
      for (const p of all) {
        const [x, y] = this.eye(...p);
        a = Math.min(a, x);
        b = Math.min(b, y);
        c = Math.max(c, x);
        d = Math.max(d, y);
      }
      return [a, b, c - a, d - b];
    });
  }
  // everything a reading has to know (scan/course.js)
  get info() {
    return {
      tickets: this.tickets,
      layout: this.layout,
      cardboard: [...this.hand.box.c],
      covered: this.model.covered,
      units: this.model.units
        .filter((u) => u.h.where === "shelf")
        .map((u) => ({ product: u.product, kind: u.kind, lane: u.lane, row: u.row, p: u.p.toArray(), q: u.q.toArray() })),
    };
  }
}
export { PRODUCTS };

const TURNS = 0.07; // of the way of a passing car (1.7 s)
// Everything that has to be ready before a picture: the room for this moment, the shadow, the soft light. Called by the stage before it draws.
export class Lights {
  constructor(shop, light) {
    this.shop = shop;
    this.light = light;
    this.version = -1;
  }
  // are more pictures needed until the light has settled?
  get due() {
    return this.shop.stir > 0 || this.version !== this.light.version || !!this.shop.cache?.busy || this.light.yields;
  }
  // all of them at once: for a picture under another light, and back again (stage.picture)
  settle() {
    for (let i = 0; i < 24 && this.due; i++) this.draw();
  }
  draw() {
    const { shop, light } = this,
      { shade, cache, layout: L } = shop,
      fresh = this.version !== light.version;
    if (!cache || !light.m) return;
    light.draw();
    if (light.yields) light.yield();
    const n = shop.stage.resting;
    if (shade && (fresh || shop.stir > 0 || n)) {
      // n: which of the shifted pictures at rest
      const [bx, by, bz] = shop.hand.box.c,
        b = { x: bx, y: by, z: bz },
        B = L.box,
        hi = Math.min(
          5.2,
          shop.model.units.reduce((m, u) => (u.hidden ? m : Math.max(m, u.p.y + 2.4)), 2.4),
        ),
        low = L.floor,
        T = L.tray,
        t = L.trayAt,
        back = L.board.z - L.board.d / 2,
        front = L.board.z + L.board.d / 2;
      const { car, sun } = light.m,
        way = car.power > 0 ? light.now.car : -1, // 0..1: how far the car is
        end = Math.min(way, 1 - way), // to the nearer end of its way
        passes = end > TURNS;
      // the shadow picture is turned to the car soon after it has come and back to the street before it has gone; for a moment on both sides of that its shade is faint
      U.uByCar.value = way < 0 ? 0 : passes ? 1 + Math.min(1, (end - TURNS) / TURNS) : Math.min(1, Math.max(0, end / TURNS));
      shade.aim(
        passes ? car.way : sun.way,
        [
          [
            [-L.board.w / 2, low, back],
            [L.board.w / 2, hi, front],
          ],
          [
            [b.x - B.w / 2, b.y, b.z - B.d / 2],
            [b.x + B.w / 2, b.y + B.h + 0.05, b.z + B.d / 2],
          ],
          [
            [t[0] - T.w / 2 - 0.3, low, t[2] - T.d / 2 - 0.2],
            [t[0] + T.w / 2 + 0.3, hi > 2.5 ? hi : low + 1.1, t[2] + T.d / 2 + 0.3],
          ],
        ],
        n ? [n[0], n[1]] : null,
      );
      shade.draw();
    }
    if (fresh) cache.touch(8);
    if (shop.stir > 0) {
      cache.touch(4);
      shop.stir--;
    }
    this.version = light.version;
    this.turn = (this.turn || 0) + 1;
    if (this.turn % (shop.stage.every || 1) === 0 || cache.left > 6) cache.step(1);
  }
}
