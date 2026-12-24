// Back closes the window on top (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { windowPlaces } from "./window-places.ts";

/** A tab whose Back is told a moment later, as in a browser. */
function tab() {
  const states: unknown[] = [{ page: "dashboard" }];
  let at = 0;
  let waiting = 0;
  const history = {
    get state() {
      return states[at];
    },
    pushState: (data: unknown) => {
      states.splice(at + 1, states.length, data);
      at += 1;
    },
    back: () => void waiting++,
  };
  const places = windowPlaces(history);
  const settle = () => {
    for (; waiting > 0; waiting--) {
      at -= 1;
      places.moved();
    }
  };
  return { places, history, settle, at: () => at, pressBack: () => (history.back(), settle()) };
}

test("Back closes the window on top, then the one under it, and stays on the page", () => {
  const t = tab();
  const closed: string[] = [];
  const leave: Record<string, () => void> = {};
  const open = (name: string) => (leave[name] = t.places.take(() => (closed.push(name), leave[name]())));
  open("changes");
  open("photos");
  assert.equal(t.at(), 2);
  t.pressBack();
  assert.deepEqual([closed, t.at()], [["photos"], 1]);
  t.pressBack();
  assert.deepEqual([closed, t.at()], [["photos", "changes"], 0]);
});

test("a window closed by its cross gives its place back, and the one under it stays open", () => {
  const t = tab();
  const closed: string[] = [];
  t.places.take(() => closed.push("changes"));
  const leavePhotos = t.places.take(() => closed.push("photos"));
  leavePhotos();
  t.settle();
  assert.deepEqual([closed, t.at()], [[], 1]);
  t.pressBack();
  assert.deepEqual([closed, t.at()], [["changes"], 0]);
});

test("a window that goes with its page does not take the new page back", () => {
  const t = tab();
  const leave = t.places.take(() => {});
  t.history.pushState({ page: "label" });
  leave();
  t.settle();
  assert.deepEqual([t.history.state, t.at()], [{ page: "label" }, 2]);
});

test("what the page keeps in its place stays there", () => {
  const t = tab();
  t.places.take(() => {});
  assert.deepEqual(t.history.state, { page: "dashboard", window: 1 });
});
