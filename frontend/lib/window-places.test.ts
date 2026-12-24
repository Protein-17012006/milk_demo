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
  let places = windowPlaces(history);
  const settle = () => {
    while (waiting > 0) {
      waiting -= 1;
      at -= 1;
      places.moved();
    }
  };
  const pressForward = () => {
    at += 1;
    places.moved();
    settle();
  };
  const reload = () => {
    places = windowPlaces(history, 100);
    places.leave();
    settle();
  };
  return { take: (close: () => void) => places.take(close), after: (act: () => void) => places.after(act), history, settle, at: () => at, pressBack: () => (history.back(), settle()), pressForward, reload };
}

test("Back closes the window on top, then the one under it, and stays on the page", () => {
  const t = tab();
  const closed: string[] = [];
  const leave: Record<string, () => void> = {};
  const open = (name: string) => (leave[name] = t.take(() => (closed.push(name), leave[name]())));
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
  t.take(() => closed.push("changes"));
  const leavePhotos = t.take(() => closed.push("photos"));
  leavePhotos();
  t.settle();
  assert.deepEqual([closed, t.at()], [[], 1]);
  t.pressBack();
  assert.deepEqual([closed, t.at()], [["changes"], 0]);
});

test("a window that goes with its page does not take the new page back", () => {
  const t = tab();
  const leave = t.take(() => {});
  t.history.pushState({ page: "label" });
  leave();
  t.settle();
  assert.deepEqual([t.history.state, t.at()], [{ page: "label" }, 2]);
});

test("what the page keeps in its place stays there", () => {
  const t = tab();
  t.take(() => {});
  assert.deepEqual(t.history.state, { page: "dashboard", window: 1 });
});

test("Forward to a window that was closed comes back at once, and the one under it stays open", () => {
  const t = tab();
  const closed: string[] = [];
  t.take(() => closed.push("changes"));
  const leavePhotos: () => void = t.take(() => (closed.push("photos"), leavePhotos()));
  t.pressBack();
  t.pressForward();
  assert.deepEqual([closed, t.at()], [["photos"], 1]);
  t.pressBack();
  assert.deepEqual([closed, t.at()], [["photos", "changes"], 0]);
  t.pressForward();
  assert.equal(t.at(), 0);
});

test("a page loaded again has no window, and none of its old places is left to go back through", () => {
  const t = tab();
  t.take(() => {});
  t.take(() => {});
  t.reload();
  assert.equal(t.at(), 0);
});

test("two windows that close in one moment leave no place behind", () => {
  const t = tab();
  const changes = t.take(() => {});
  const photos = t.take(() => {});
  photos();
  changes();
  t.settle();
  assert.equal(t.at(), 0);
});

test("what has to wait for the places runs at once when none is being left", () => {
  const t = tab();
  const ran: number[] = [];
  t.after(() => ran.push(t.at()));
  assert.deepEqual(ran, [0]);
  t.take(() => {}); // open, not leaving
  t.after(() => ran.push(t.at()));
  assert.deepEqual(ran, [0, 1]);
});

test("after windows that go with the session, it runs once, when the last place was left", () => {
  const t = tab();
  const changes = t.take(() => {});
  const photos = t.take(() => {});
  changes(); // the window underneath is taken away first: its place is not on top yet
  photos();
  const ran: number[] = [];
  t.after(() => ran.push(t.at())); // to the login page: a Back that comes later would undo it
  assert.deepEqual(ran, []);
  t.settle();
  assert.deepEqual(ran, [0]);
  t.pressBack();
  assert.deepEqual(ran, [0]);
});
