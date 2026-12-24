// Work opened from Home (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { leaveHome, returnHome, takeLine } from "./home-work.ts";

function tab() {
  const went: number[] = [];
  return { went, go: (by?: number) => void went.push(by ?? 0) };
}

test("a window opened from Home closes back to it, one opened on its own page does not", () => {
  const history = tab();
  assert.equal(returnHome("alerts", 1, history), false);
  leaveHome("alerts");
  assert.equal(returnHome("readings", 1, history), false); // another window
  assert.equal(returnHome("alerts", 2, history), true);
  assert.deepEqual(history.went, [-2]);
  assert.equal(takeLine(), "alerts"); // Home puts the keyboard back on the line
  assert.equal(takeLine(), null);
});

test("closed twice before Home is there, it goes back once", () => {
  const history = tab();
  leaveHome("readings");
  assert.equal(returnHome("readings", 1, history), true);
  assert.equal(returnHome("readings", 1, history), true);
  assert.deepEqual(history.went, [-1]);
});

test("Forward opens the window again, and it closes back to Home again", () => {
  const history = tab();
  leaveHome("readings");
  returnHome("readings", 1, history);
  takeLine();
  assert.equal(returnHome("readings", 1, history), true);
  assert.deepEqual(history.went, [-1, -1]);
  assert.equal(takeLine(), "readings");
});
