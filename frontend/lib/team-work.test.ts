// The team's waiting work: one name each, and what is counted (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { AlertGoal } from "./alert-goal";
import { waitingRows } from "./team-work.ts";

const goal = (state: AlertGoal["state"], left: number): AlertGoal => ({ state, left, answered: 10 - left, right: 0 });

const FRAMES = { key: "frames", text: "frames to label", why: "to see how well the camera reads the shelf", href: "/label/" };
const ALERTS = { key: "alerts", text: "past alerts to review", why: "to see how often alerts are right", href: "/label/?alerts=1" };

test("Home has two lines of work: the frames, then the answers still missing about alerts", () => {
  assert.deepEqual(waitingRows({ frames: 411, alerts: goal("ask", 10) }), [
    { ...FRAMES, n: "411" },
    { ...ALERTS, n: "10" },
  ]);
  assert.equal(waitingRows({ frames: 1204, alerts: null })[0].n, "1,204");
});

test("one frame and one alert are said in the singular", () => {
  assert.deepEqual(
    waitingRows({ frames: 1, alerts: goal("ask", 1) }).map((r) => [r.n, r.text]),
    [
      ["1", "frame to label"],
      ["1", "past alert to review"],
    ]
  );
});

test("no line where nothing is to do: no frame waiting, enough answers, or too few alerts ever to get there", () => {
  assert.deepEqual(waitingRows({ frames: 0, alerts: goal("done", 0) }), []);
  assert.deepEqual(waitingRows({ frames: 0, alerts: goal("few", 4) }), []);
  assert.deepEqual(waitingRows({ frames: 0, alerts: goal("ask", 3) }).map((r) => r.key), ["alerts"]);
  assert.deepEqual(waitingRows({ frames: 2, alerts: goal("done", 0) }).map((r) => r.key), ["frames"]);
});

test("a count that is not known is a dash, and its line still opens the work", () => {
  assert.deepEqual(waitingRows({ frames: null, alerts: null }), [
    { ...FRAMES, n: "—" },
    { ...ALERTS, n: "—" },
  ]);
});
