// Where everything stands. One unit is 100 mm; x runs along the shelf, z comes towards the visitor, y = 0 is the shelf board.
// Two arrangements: a wide shelf, and a narrow one (phones) with one lane per product, so a finger always meets one lane only.
//
// Six products of three shapes. Every product has its own number of lanes and its own steps, so all of that belongs to the product (the zone), not to the shape.
// How far apart two products stand is ruled by the cardboard box: it can be put over any of them and must not cut through the goods of its neighbours.
// The box is as wide as the widest goods (two lanes of cans, on the phone one tin); half of it is free on both sides of every product's middle.
import { SIZE } from "./three/shapes.js";
import { WITH_BOX } from "./config.mjs";

const can = [0.77, 0.78],
  tin = [0, 0.6],
  brick = [0.53, 0.415]; // from lane to lane, from row to row
const WIDE = {
  name: "wide",
  total: 9.9,
  deep: 1.155,
  floor: -1.05,
  box: 1.56,
  home: 4.235,
  inner: 5.03,
  tray: { w: 5.01, d: 2.56, h: 0.62 },
  trayAt: [-1.3, 3.655],
  goods: {
    red: [-4.23, 2, 3, can, 4],
    yellow: [-2.63, 2, 3, can, 2],
    spam: [-1.05, 1, 3, tin, 3],
    green: [0.27, 2, 5, brick, 5],
    cocoa: [1.59, 2, 5, brick, 4],
    milk: [2.91, 2, 5, brick, 6],
  }, // middle, lanes, rows that fit, steps, units at the start
};
const NARROW = {
  name: "narrow",
  total: 6.18,
  deep: 1.545,
  floor: -0.8,
  box: 1.0,
  home: 2.636,
  inner: 3.17,
  tray: { w: 3.7, d: 2.56, h: 0.62 },
  trayAt: [-0.05, 3.895],
  goods: {
    red: [-2.66, 1, 4, can, 3],
    yellow: [-1.75, 1, 4, can, 2],
    spam: [-0.742, 1, 4, tin, 3],
    green: [0.266, 1, 6, brick, 4],
    cocoa: [1.056, 1, 6, brick, 3],
    milk: [1.846, 1, 6, brick, 4],
  },
};
const WIDEST = { can: 0.3905, tin: 0.488, brick: 0.25 }; // from the middle of a lane to the side of what stands in it (a can is widest at its lid)

// Without the box the milk stands in its place, too: the same units in more lanes, clear of the divider that is part of the shelf
if (!WITH_BOX) {
  WIDE.goods.milk = [3.4475, 4, 5, [0.535, 0.415], 6];
  NARROW.goods.milk = [2.173, 2, 6, [0.654, 0.415], 4];
}

export function makeLayout(narrow, products) {
  const A = narrow ? NARROW : WIDE,
    { total, deep } = A;
  const zones = products.map(({ id, kind }) => {
    const [x, lanes, rows, pitch, n] = A.goods[id];
    return { id, kind, x, lanes, rows, pitch, n, half: SIZE[kind].d / 2, reach: ((lanes - 1) / 2) * pitch[0] + WIDEST[kind] };
  });
  // a zone ends half way between its goods and the next ones: there the divider stands. x0, x1: its two ends; w: twice the shorter way from its middle to an end
  zones.forEach((z, k) => {
    const l = zones[k - 1],
      r = zones[k + 1];
    z.x0 = l ? (l.x + l.reach + z.x - z.reach) / 2 : -A.inner;
    z.x1 = r ? (z.x + z.reach + r.x - r.reach) / 2 : WITH_BOX ? (z.x + z.reach + A.home - A.box / 2) / 2 : A.inner;
  });
  for (const z of zones) z.w = 2 * Math.min(z.x - z.x0, z.x1 - z.x);
  // place of one unit: lanes from left to right, rows from the front to the back; all fronts stand on one line
  const spot = (zone, lane, row) => [zone.x + (lane - (zone.lanes - 1) / 2) * zone.pitch[0], 0, deep - zone.half - row * zone.pitch[1]];
  const by = (what) => Object.fromEntries(zones.map((z) => [z.id, z[what]]));
  const box = WITH_BOX ? { w: A.box, d: 2 * deep + 0.09, h: 2.52 } : { w: 0.01, d: 0.01, h: 0.01 }, // (none: a grain far to the right, which the hand, the light and the marks never meet)
    board = { w: total + 0.3, d: 2 * deep + 0.42, z: 0.03 };
  return {
    name: A.name,
    narrow,
    total,
    goodsW: zones.at(-1).x1 + total / 2,
    deep,
    zones,
    spot,
    box,
    board,
    tray: A.tray,
    trayAt: [A.trayAt[0], A.floor, A.trayAt[1]],
    boxHome: [WITH_BOX ? A.home : 14, 0, 0],
    floor: A.floor,
    size: SIZE,
    lanes: by("lanes"),
    rows: by("rows"),
    pitch: by("pitch"),
    counts: by("n"),
  };
}
