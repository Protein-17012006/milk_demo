// The things around the goods: the shelf with its panel, dividers and tickets, the pushers behind every lane, the visitor's wire basket, the cardboard box.
import * as THREE from "three";
import { many } from "./goods.js";
import { SIZE } from "./pack.js";

const mesh = (g, m, order = 0) => {
  const o = new THREE.Mesh(g, m);
  o.frustumCulled = false;
  o.renderOrder = order;
  return o;
};

export function buildShelf(kit) {
  const g = new THREE.Group();
  g.add(mesh(kit.shapes.shelf, kit.fixed, 1), mesh(kit.shapes["shelf-trong"], kit.clear, 12));
  return g;
}
export function buildTray(L, kit) {
  const g = new THREE.Group();
  g.add(mesh(kit.shapes.basket, kit.wire, 2));
  g.position.set(...L.trayAt);
  return g;
}
export function buildBox(L, kit) {
  const g = new THREE.Group();
  g.add(mesh(kit.shapes.box, kit.carton, 1));
  g.position.set(...L.boxHome);
  return g;
}

// One pusher a lane: a spring behind the last unit presses the row to the front. In an empty lane it stands at the front, bare.
export class Pushers {
  constructor(L, kit) {
    this.L = L;
    this.group = new THREE.Group();
    this.lanes = [];
    const front = L.board.z + L.board.d / 2,
      back = L.board.z - L.board.d / 2;
    this.front = front;
    this.back = back;
    L.zones.forEach((z, product) => {
      for (let lane = 0; lane < z.lanes; lane++) this.lanes.push({ product, lane, kind: z.kind, x: z.x + (lane - (z.lanes - 1) / 2) * z.pitch[0] });
    });
    this.kinds = ["can", "tin", "brick"].map((kind) => {
      const mine = this.lanes.filter((l) => l.kind === kind),
        g = many(kit.shapes["pusher_" + kind], mine.length);
      mine.forEach((l, n) => {
        l.g = g;
        l.n = n;
        g.attributes.aQ.setXYZW(n, 0, 0, 0, 1);
      });
      const m = mesh(g, kit.pusher, 1);
      this.group.add(m);
      return m;
    });
    // the flat springs on the board: one small strip a lane
    const t = kit.shapes.tape,
      P = t.attributes.position,
      f = t.userData.size,
      n = this.lanes.length,
      g = (this.tape = new THREE.BufferGeometry()),
      pos = new Float32Array(n * 16),
      nor = new Float32Array(n * 16),
      mat = new Uint8Array(n * 16),
      idx = [];
    this.strip = Array.from({ length: 4 }, (_, i) => [P.getX(i) * f, P.getY(i) * f, P.getZ(i) * f]);
    for (let l = 0; l < n; l++) {
      for (let i = 0; i < 4; i++) {
        nor.set([0, 1, 0, 0], (l * 4 + i) * 4);
        mat[(l * 4 + i) * 4] = t.attributes.aMat.getX(i);
      }
      for (const i of t.index.array) idx.push(l * 4 + i);
    }
    g.setAttribute("position", new THREE.BufferAttribute(pos, 4).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute("normal", new THREE.BufferAttribute(nor, 4));
    g.setAttribute("aMat", new THREE.BufferAttribute(mat, 4));
    g.setIndex(idx);
    g.userData.size = SIZE;
    this.group.add(mesh(g, kit.fixed, 1));
  }
  // to: how far forward each pusher stands, lane by lane, as the springs of the hand say (hand/hand.js)
  place(to) {
    this.lanes.forEach((l, k) => {
      l.g.attributes.aP.setXYZW(l.n, l.x, 0, to[k], 60);
      const long = Math.max(0.001, this.front - 0.16 - to[k]),
        p = this.tape.attributes.position;
      this.strip.forEach(([x, y, z], i) => p.setXYZW(k * 4 + i, (l.x + x) / SIZE, y / SIZE, (to[k] + z * long) / SIZE, 1));
    });
    this.tape.attributes.position.needsUpdate = true;
    for (const m of this.kinds) m.geometry.attributes.aP.needsUpdate = true;
  }
}
