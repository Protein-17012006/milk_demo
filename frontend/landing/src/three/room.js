// What stands and hangs round the shelf further down the page: the counter as a piece of furniture with wall and floor, the shop's camera, the strip lamp, the cooler. It comes in the second pack, long before anybody gets there.
import * as THREE from "three";
import { thingMaterial, pageMaterial, sheetMaterial } from "./materials.js";
import { FAR } from "./pack.js";
import { MATERIALS } from "../data.gen.js";

const PAGE = MATERIALS.findIndex((m) => m.name === "SET_page_top"); // the flat top of the counter is left out below: that is the page itself

const mesh = (g, m, order = 0) => {
    const o = new THREE.Mesh(g, m);
    o.frustumCulled = false;
    o.renderOrder = order;
    return o;
  };
export const counterOf = (L) => ({ x0: -L.board.w / 2 - 0.5, x1: L.board.w / 2 + 0.5, z0: L.board.z - L.board.d / 2 - 0.45, z1: L.trayAt[2] + L.tray.d / 2 + 0.75 });
export const WALL = -15,
  LOW = 9; // the wall behind the counter, how far the floor lies under it

const sheet = (w, h, up) => {
  const g = new THREE.PlaneGeometry(w, h);
  if (up) g.rotateX(-Math.PI / 2);
  const a = g.attributes.position.array;
  g.userData.size = 1;
  g.setAttribute(
    "position",
    new THREE.BufferAttribute(
      Float32Array.from({ length: 16 }, (_, i) => (i % 4 === 3 ? 1 : a[Math.floor(i / 4) * 3 + (i % 4)])),
      4,
    ),
  );
  g.setAttribute(
    "normal",
    new THREE.BufferAttribute(
      Float32Array.from({ length: 16 }, (_, i) => (i % 4 === (up ? 1 : 2) ? 1 : 0)),
      4,
    ),
  );
  return g;
};

// The counter: its plate is still the page (the plane of the shop draws it), so here is only its edge and its body; wall and floor are the page as well, with the light of the window on them.
export function buildCounter(L, kit, show) {
  const g = new THREE.Group(),
    c = kit.shapes.counter,
    mat = c.attributes.aMat,
    body = [];
  for (let k = 0; k < c.index.count; k += 3)
    if (!(mat.getX(c.index.array[k]) === PAGE && [0, 1, 2].every((i) => c.attributes.normal.getY(c.index.array[k + i]) > 0.99)))
      body.push(c.index.array[k], c.index.array[k + 1], c.index.array[k + 2]);
  const b = new THREE.BufferGeometry();
  for (const n of Object.keys(c.attributes)) b.setAttribute(n, c.attributes[n]);
  b.setIndex(body);
  b.userData = c.userData;
  g.add(mesh(b, thingMaterial({ show, size: FAR, away: true }), 3));
  const wall = mesh(sheet(240, 150), pageMaterial({ wall: 2, show }), 4),
    floor = mesh(sheet(240, 120, true), pageMaterial({ wall: 1, show }), 4);
  wall.position.set(0, 45, WALL);
  floor.position.set(0, L.floor - LOW, WALL + 60);
  /* it ends at the wall: behind it, it would paint over the wall's foot */ g.add(wall, floor);
  return g;
}
// The glass of the camera is seen through itself: its far side has to be painted before its near one, or teeth stand where the rows of both cross. One only ever looks at it from the visitor's side
function farFirst(g, x, z) {
  const P = g.attributes.position,
    I = g.index.array,
    depth = (k) => [0, 1, 2].reduce((s, i) => s + x * P.getX(I[k + i]) + z * P.getZ(I[k + i]), 0),
    order = Array.from({ length: I.length / 3 }, (_, k) => [depth(3 * k), I[3 * k], I[3 * k + 1], I[3 * k + 2]]).sort((a, b) => a[0] - b[0]);
  order.forEach((t, k) => I.set(t.slice(1), 3 * k));
  return g;
}
export function buildCamera(kit, show) {
  const g = new THREE.Group();
  g.add(
    mesh(kit.shapes.camera, thingMaterial({ show, size: FAR, away: true }), 3),
    mesh(farFirst(kit.shapes["camera-trong"], 0.3, 0.95), thingMaterial({ clear: true, show, size: FAR, away: true }), 12),
  );
  g.position.set(...kit.at.camera);
  return g;
}
export function buildLamp(kit, show) {
  const g = mesh(kit.shapes.lamp || kit.shapes.lamp_narrow, thingMaterial({ show, size: FAR, away: true }), 3);
  g.position.set(...kit.at.lamp);
  return g;
}

// A glass door cooler at the right edge of a wide window, a step out of focus: one picture on a sheet that stands square to the view of the place "side". It makes the place a shop.
export function buildCooler({ map, centre, right, up, size: [w, h] }, show) {
  const g = new THREE.BufferGeometry(),
    at = (a, b) => [0, 1, 2].map((i) => centre[i] + (right[i] * a * w) / 2 + (up[i] * b * h) / 2);
  g.setAttribute("position", new THREE.Float32BufferAttribute([...at(-1, -1), ...at(1, -1), ...at(1, 1), ...at(-1, 1)], 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
  g.setIndex([0, 1, 2, 0, 2, 3]);
  map.wrapS = map.wrapT = THREE.ClampToEdgeWrapping;
  return mesh(g, sheetMaterial(map, show), 5); // after the wall and the floor, before the counter
}
