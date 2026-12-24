// Everything the packs hold, ready for the scene: shapes, pictures, materials. "first" is what the first screen needs, "later" the room round it; the places ask for their own packs by name: await kit.pack("kitchen").
import * as THREE from "three";
import { Pack, threeShapes, toGeometry, FAR } from "./pack.js";
import { capMaterial, goodsMaterial, thingMaterial, wireMaterial, pageMaterial, how } from "./materials.js";
import { U } from "./light.js";
import { turn, shown } from "../rehearse.js";

const REGIONS = { rong: { big: [-9, -7, 19, 15], fine: [-5, 0.6, 8.8, 5.6], dyn: [-4.6, 1.2, 7.2, 4.8] }, hep: { big: [-7, -7, 14, 15], fine: [-3.4, 1, 6.8, 5.6], dyn: [-3, 1.4, 6, 4.8] } };

export class Kit {
  // where: name -> address or ArrayBuffer. narrow: the phone's shelf, the phone's pictures
  constructor(where, narrow) { this.where = where; this.narrow = narrow; this.shapes = {}; this.packs = new Map(); }
  // A pack by its name (goi/<name>.cjs), read once: .arrays(name), .texture(name, how), .picture(name), .file(name), .head
  pack(name) { if (!this.packs.has(name)) this.packs.set(name, this.where(`${this.narrow ? "phone" : "computer"}-${name}`).then(Pack.open).catch((e) => { this.packs.delete(name); throw e; })); return this.packs.get(name); }
  async first(light, sharp = 8) {
    const p = (this.main = await this.pack("first")), S = p.head.s, colour = { srgb: true, repeat: true }, got = new Map(), tex = (n, o) => { if (!got.has(n)) got.set(n, p.texture(n, { sharp, ...o })); return got.get(n); }; // a picture that several goods share is read once
    const of = async (id) => { const h = S[id].pics, [map, orm, bump] = await Promise.all([tex(h.map, colour), tex(h.orm, { repeat: true }), tex(h.normal, { repeat: true })]); return { map, orm, bump }; };
    const pictures = Promise.all([of("can"), tex("nhan-red", colour), tex("nhan-yellow", colour), of("spam"), of("green"), of("cocoa"), of("milk"), tex("ke-bong"), tex("ve-gia", { srgb: true }), tex("thung-mau", { srgb: true }), tex("thung-noi"), tex("quay-nen", { mips: false }), tex("quay-nen-trong", { mips: false }), tex("quay-gio", { mips: false }), tex("quay-lai", { mips: false }), light.load(p)]);
    // the three shapes of every product (both flavours of crisps share the can). They are made while the browser unpacks the pictures beside the page, one product after the other, so that a press in between is answered
    await turn(); const cans = threeShapes(p, "can"); this.goods = { red: cans, yellow: cans }; for (const n of ["spam", "green", "cocoa", "milk"]) { await turn(); this.goods[n] = threeShapes(p, n); } await turn(); this.caps = threeShapes(p, "cap");
    for (const n of ["shelf", "shelf-trong", "pusher_can", "pusher_tin", "pusher_brick", "tape", "basket", "box"]) this.shapes[n] = toGeometry(p.arrays(n)); await turn();
    // what is printed on them
    const [can, red, yellow, spam, green, cocoa, milk, ao, tickets, boxMap, boxBump, still, empty, fine, back] = await pictures; await turn();
    this.print = { red: { ...can, label: red }, yellow: { ...can, label: yellow }, spam: { ...spam, label: spam.map, kind: 2 }, green: { ...green, label: green.map, kind: 1 }, cocoa: { ...cocoa, label: cocoa.map, kind: 1 }, milk: { ...milk, label: milk.map, kind: 1 } };
    this.tex = { ao, tickets, boxMap, boxBump }; const r = REGIONS[this.narrow ? "hep" : "rong"];
    if (still) { U.uStill.value = still; U.uStillEmpty.value = empty || still; U.uFine.value = fine; } if (back) U.uBack.value = back; U.uStillAt.value.set(...r.big); U.uFineAt.value.set(...r.fine); U.uDyn.value.set(...r.dyn); this.materials(); return this;
  }
  // Every picture of the first pack goes to the card, one at a time. All of them in the first picture of the shelf would hold the page for 0.07 s, four times that on a slow processor.
  // hurried(): somebody is scrolling already. For him a picture is shown after every 8 ms of it
  async upload(gl, hurried = () => false) {
    let from = performance.now();
    const all = [...Object.values(this.print).flatMap((o) => [o.map, o.orm, o.bump, o.label]), ...Object.values(this.tex), ...["uStill", "uStillEmpty", "uFine", "uBack", "uPane"].map((n) => U[n].value)];
    for (const t of new Set(all)) if (t?.isTexture && t.image) { gl.initTexture(t); if (hurried() && performance.now() - from > 8) { await shown(); from = performance.now(); } else await turn(); }
  }
  // also called again when the step of quality changes
  materials() {
    const t = this.tex, wrapUV = this.main.head.s.can.wrapUV, prints = {}; for (const [n, { map, ...o }] of Object.entries(this.print)) prints[n] = goodsMaterial({ ...o, ink: map, wrapUV: o.kind ? [0, 0, 1, 1] : wrapUV });
    this.prints = prints; this.cap = capMaterial(); this.fixed = thingMaterial({ map: t.tickets, ao: t.ao }); this.clear = thingMaterial({ clear: true }); this.pusher = thingMaterial({ many: true, ao: t.ao }); this.carton = thingMaterial({ map: t.boxMap, bump: t.boxBump, unit: 24 }); this.wire = wireMaterial(); this.page = pageMaterial();
  }
  // the room round the shelf (furniture.js)
  async later() {
    if (this.rest) return this.rest; const p = await this.pack("later"); this.at = { camera: p.head.camera, lamp: p.head.lamp }; this.things(p);
    if (p.head.cooler) this.cooler = { ...p.head.cooler, map: await p.texture("tu-phong", { sharp: 4 }) }; return (this.rest = p);
  }
  // the shapes of a pack that wear thingMaterial (goi: thing(...)), under their names in kit.shapes. They may lie further off than the goods, so make the material with size: FAR
  things(p) { for (const n of Object.keys(p.head.s)) this.shapes[n] ??= toGeometry(p.arrays(n), FAR); return this.shapes; }
}
export { how, THREE };
