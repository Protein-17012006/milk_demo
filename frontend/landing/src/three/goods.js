// The packages: one instanced mesh per product and variant (a straight one, one with a dent, one with a crooked lid), the list of upright posts that stand in each other's light, and the same places for the shadow.
import * as THREE from "three";
import { posts } from "./materials.js";
import { INKS } from "../data.gen.js";
import { standIn } from "./shade.js";
import { U } from "./light.js";
import { SIZE } from "./shapes.js";
import { SIZE as UNIT } from "./pack.js";

const BOARD = [0.46, 0.35, 0.235],
  UP = new THREE.Vector3(),
  SX = new THREE.Vector3(),
  SZ = new THREE.Vector3(),
  CAN = { r: 0.372, h: 2.3 },
  KIND = { can: 0, brick: 1, tin: 2 },
  FOOT = { w: 0.94, d: 0.508, h: 0.784 }; // the numbers of the shapes in the shaders; a tin takes light away as wide as it stands, its seam hangs over a little
const many = (g, n, sides = false) => {
  const o = new THREE.InstancedBufferGeometry();
  for (const k of Object.keys(g.attributes)) o.setAttribute(k, g.attributes[k]);
  o.setIndex(g.index);
  o.userData = { ...g.userData };
  o.boundingSphere = g.boundingSphere;
  o.instanceCount = n;
  for (const k of sides ? ["aP", "aQ", "aL", "aR"] : ["aP", "aQ"])
    o.setAttribute(
      k,
      new THREE.InstancedBufferAttribute(new Float32Array(n * (k === "aP" || k === "aQ" ? 4 : 3)), k === "aP" || k === "aQ" ? 4 : 3).setUsage(THREE.DynamicDrawUsage),
    );
  return o;
};
export { many };

// where round a can the tab of its seal comes down over the print (radians from the front): it is the only thing there that stands off the paper. Every one of the three shapes has it somewhere else
const tabs = new Map();
const tabOf = (g) => {
  if (!tabs.has(g)) {
    const p = g.attributes.position;
    let x = 0,
      z = 0;
    for (let i = 0; i < p.count; i++) {
      const q = [p.getX(i), p.getY(i), p.getZ(i)].map((v) => v * UNIT);
      if (q[1] > 2.13 && q[1] < 2.2 && Math.hypot(q[0], q[2]) > 0.3695) {
        x += q[0];
        z += q[2];
      }
    }
    tabs.set(g, Math.atan2(x, z));
  }
  return tabs.get(g);
};
export const feet = {
  uFoot: { value: Array.from({ length: 24 }, () => new THREE.Vector4(0, 0, 0, -1)) },
  uQ: { value: Array.from({ length: 24 }, () => new THREE.Vector4(0, 0, 0, 1)) },
  uUnits: { value: 0 },
};

export class Goods {
  // items: [{ id, product, kind, lane, row, where, p: its foot, q: its turn, hidden }]; kit: shapes and pictures (assets.js)
  constructor(products, items, kit) {
    this.items = items;
    this.group = new THREE.Group();
    this.meshes = [];
    this.caps = [];
    const sets = new Map();
    for (const i of items) {
      i.shape = (i.row + 2 * i.lane + i.product) % 3;
      const k = i.product * 3 + i.shape;
      if (!sets.has(k)) sets.set(k, []);
      sets.get(k).push(i);
      i.ink = INKS[products[i.product].id];
    }
    for (const [k, mine] of [...sets].sort((a, b) => a[0] - b[0])) {
      const { id, kind } = products[Math.floor(k / 3)],
        g = many(kit.goods[id][k % 3], mine.length, true),
        m = new THREE.Mesh(g, kit.prints[id]);
      m.frustumCulled = false;
      m.matrixAutoUpdate = false;
      if (kind === "can") {
        const at = tabOf(kit.goods[id][k % 3]);
        m.onBeforeRender = (r, s, c, q, material) => {
          material.uniforms.uTab.value = at;
          material.uniformsNeedUpdate = true;
        }; // both shapes share one material
      }
      mine.forEach((i, n) => {
        i.mesh = m;
        i.n = n;
      });
      this.group.add(m);
      this.meshes.push(m);
      if (kind === "can") {
        const c = many(kit.caps[k % 3], mine.length),
          o = new THREE.Mesh(c, kit.cap);
        c.setAttribute("aP", g.attributes.aP);
        c.setAttribute("aQ", g.attributes.aQ);
        o.frustumCulled = false;
        o.matrixAutoUpdate = false;
        o.renderOrder = 11;
        this.group.add(o);
        this.caps.push(o);
      } // the clear cap: the same places as its can
    }
    this.stand = Object.keys(KIND).map((kind) => {
      const mine = items.filter((i) => i.kind === kind),
        g = many(standIn(kind), mine.length);
      mine.forEach((i, n) => {
        i.dark = g;
        i.d = n;
      });
      return g;
    });
    feet.uUnits.value = items.length;
  }
  // Writes every place into the meshes, into the light and into the shadow.
  update(box) {
    const list = [];
    for (const i of this.items) {
      const { p, q } = i,
        on = i.hidden ? 0 : i.id + 1;
      for (const [g, n] of [
        [i.mesh.geometry, i.n],
        [i.dark, i.d],
      ]) {
        g.attributes.aP.setXYZW(n, p.x, p.y, p.z, on);
        g.attributes.aQ.setXYZW(n, q.x, q.y, q.z, q.w);
        g.attributes.aP.needsUpdate = g.attributes.aQ.needsUpdate = true;
      }
      const can = i.kind === "can",
        B = i.kind === "tin" ? FOOT : SIZE[i.kind];
      feet.uFoot.value[i.id].set(p.x, p.y, p.z, on ? KIND[i.kind] : -1);
      feet.uQ.value[i.id].set(q.x, q.y, q.z, q.w);
      if (!on) continue;
      UP.set(0, 1, 0).applyQuaternion(q);
      const H = B.h,
        up = Math.abs(UP.y),
        x = p.x + (UP.x * H) / 2,
        y = p.y + (UP.y * H) / 2,
        z = p.z + (UP.z * H) / 2,
        r = CAN.r;
      if (up > 0.93 && can)
        list.push([i, [x, z, r, 0], [y - (H / 2) * up, y + (H / 2) * up]]); // upright: a round post
      else {
        // lying, leaning or in the air: the upright box around it, and which share of that box it really fills (seen from above)
        const half = can
          ? (k) => (H / 2) * Math.abs(k(UP)) + CAN.r * Math.sqrt(Math.max(0, 1 - k(UP) ** 2))
          : (k) => (H / 2) * Math.abs(k(UP)) + (B.w / 2) * Math.abs(k(SX)) + (B.d / 2) * Math.abs(k(SZ));
        if (!can) {
          SX.set(1, 0, 0).applyQuaternion(q);
          SZ.set(0, 0, 1).applyQuaternion(q);
        }
        const a = half((v) => v.x),
          b = half((v) => v.z),
          tall = half((v) => v.y),
          flat = Math.sqrt(1 - up * up),
          area = can ? 2 * CAN.r * H * flat + Math.PI * CAN.r ** 2 * up : B.w * B.d * up + H * (B.w * Math.abs(SZ.y) + B.d * Math.abs(SX.y)),
          round = can ? 0.12 * CAN.r * flat : 0;
        list.push([i, [x, z, a, b], [y - tall + round, y + tall - round], 0, Math.min(1, area / (4 * a * b))]);
      }
      list.at(-1)[3] = i.loose ? 1 : 0;
    }
    // who stands left and right: its colour shows in the gloss of this one's edges
    for (const [i, a] of list)
      for (const [name, s] of [
        ["aL", -1],
        ["aR", 1],
      ]) {
        let best = 1.35,
          c = null;
        for (const [o, b] of list) {
          const dx = (b[0] - a[0]) * s,
            dz = Math.abs(b[1] - a[1]);
          if (o !== i && dx > 0.3 && dz < 0.62 && dx + dz * 0.6 < best) {
            best = dx + dz * 0.6;
            c = o.ink;
          }
        }
        if (!c && (box.x - a[0]) * s > 0.3 && (box.x - a[0]) * s < box.w / 2 + 0.9 && box.y < 1) {
          c = BOARD;
          best = 0.9;
        }
        const k = c ? Math.max(0, 1 - Math.max(0, best - 0.85) * 1.6) : 0,
          t = i.mesh.geometry.attributes[name];
        t.setXYZ(i.n, c ? c[0] * k : 0, c ? c[1] * k : 0, c ? c[2] * k : 0);
        t.needsUpdate = true;
      }
    list.sort((a, b) => b[3] - a[3]);
    const P = posts;
    list.forEach(([i, a, b, , solid = 1], n) => {
      P.uPost.value[n].set(...a);
      P.uPostB.value[n].set(b[0], b[1], solid, i.id);
      P.uInk.value[n].set(...i.ink, 2 * Math.atan2(i.q.y, i.q.w));
    });
    P.uLoose.value = list.filter((l) => l[3]).length;
    let n = list.length;
    // the cardboard box is a post as well
    P.uPost.value[n].set(box.x, box.z, box.w / 2, box.d / 2);
    P.uPostB.value[n].set(box.y, box.y + box.h, 1, 24);
    P.uInk.value[n].set(0.46, 0.35, 0.235, 0);
    n++;
    // and so is the steel panel behind the goods: it hides the dim end of the room and gives light back into the gaps between them (its holes: a fifth)
    const back = U.uBoard.value;
    P.uPost.value[n].set(0, back.y - back.z + 0.02, back.x, 0.02);
    P.uPostB.value[n].set(0, back.w, 0.8, 25);
    P.uInk.value[n].set(0.561, 0.612, 0.6, 0);
    n++;
    P.uPosts.value = n;
    U.uBoxAt.value.set(box.x, box.y, box.z, 0);
    U.uBoxSize.value.set(box.w / 2, box.h, box.d / 2, 0);
  }
  dispose() {
    for (const m of this.meshes) m.geometry.dispose();
  }
}

// Does a ray (o, d) meet this unit? Returns the distance or Infinity. The unit is taken as an upright round or square post in its own space.
const IQ = new THREE.Quaternion(),
  O = new THREE.Vector3(),
  D = new THREE.Vector3();
export function hit(item, o, d) {
  IQ.copy(item.q).invert();
  O.copy(o).sub(item.p).applyQuaternion(IQ);
  D.copy(d).applyQuaternion(IQ);
  let near = -Infinity,
    far = Infinity;
  const slab = (p, v, lo, hi) => {
    if (Math.abs(v) < 1e-9) {
      if (p < lo || p > hi) far = -Infinity;
      return;
    }
    let a = (lo - p) / v,
      b = (hi - p) / v;
    if (a > b) [a, b] = [b, a];
    near = Math.max(near, a);
    far = Math.min(far, b);
  };
  if (item.kind === "can") {
    slab(O.y, D.y, 0, 2.3);
    const a = D.x * D.x + D.z * D.z,
      b = O.x * D.x + O.z * D.z,
      c = O.x * O.x + O.z * O.z - 0.39 * 0.39,
      q = b * b - a * c;
    if (q < 0) return Infinity;
    const s = Math.sqrt(q);
    near = Math.max(near, (-b - s) / a);
    far = Math.min(far, (-b + s) / a);
  } else {
    const { w, h, d: deep } = SIZE[item.kind];
    slab(O.x, D.x, -w / 2, w / 2);
    slab(O.y, D.y, 0, h);
    slab(O.z, D.z, -deep / 2, deep / 2);
  }
  return near <= far && far > 0 ? near : Infinity;
}
