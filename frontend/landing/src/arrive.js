// The opening of the page: opening/opening.js says what happens when. Its falls (opening/falls.js) are simulated for one shelf only; if they belong to another one, the goods are set down here by
// simple rules at the same beat: from the back to the front, quickly down, a small rock on the edge of the foot, rest.
import { Opening, TIMES, open } from "./opening/opening.js";
import * as ROI from "./opening/falls.js";

const simple = (hand) => {
  const all = [...hand.units].sort((a, b) => b.lane.units.indexOf(b) - a.lane.units.indexOf(a) || a.lane.x - b.lane.x),
    keys = [];
  all.forEach((u, i) => {
    const t = 136 + (760 * i) / all.length,
      side = ((u.id * 37) % 7) / 3.5 - 1,
      a = (0.014 + 0.012 * Math.abs(side)) * (u.kind === "can" ? 1 : 0.7),
      way = [0.5 * side, 0, 1];
    keys[u.id] = [
      [t, 0.02 * side, u.kind === "can" ? 0.9 : 0.6, 0.14, -0.05, 0, 0.03 * side],
      [t + 58, 0.004 * side, 0.1, 0.02, -0.02, 0, 0.01 * side],
      [t + 84, 0, 0, 0, a * way[2], 0, -a * way[0]],
      ...[
        [130, 0],
        [190, -0.55],
        [255, 0],
        [300, 0.28],
        [345, 0],
        [375, -0.12],
        [405, 0],
      ].map(([dt, k]) => [t + 84 + dt, 0, 0, 0, a * way[2] * k, 0, -a * way[0] * k]),
    ];
  });
  return keys;
};
export class Arrival extends Opening {
  constructor(hand, how) {
    super(hand, how);
    if (!how.again && !fits(hand)) {
      this.keys = simple(hand);
      this.end = Math.max(TIMES.line[1] + 140, ...this.keys.map((k) => k.at(-1)[0]));
    }
  }
}
const fits = (hand) => open(hand.layout.narrow ? ROI.NARROW : ROI.WIDE).length === hand.units.length;
export { TIMES };
