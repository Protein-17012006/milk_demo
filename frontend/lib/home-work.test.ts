// Work opened from Home (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { leaveHome, returnHome, takeLine } from "./home-work.ts";

test("a window opened from Home closes back to it, one opened on its own page does not", () => {
  let back = 0;
  const history = { back: () => void back++ };
  assert.equal(returnHome("alerts", history), false);
  leaveHome("alerts");
  assert.equal(returnHome("readings", history), false); // another window
  assert.equal(returnHome("alerts", history), true);
  assert.equal(back, 1);
  assert.equal(takeLine(), "alerts"); // Home puts the keyboard back on the line
  assert.equal(takeLine(), null);
  assert.equal(returnHome("alerts", history), false);
});
