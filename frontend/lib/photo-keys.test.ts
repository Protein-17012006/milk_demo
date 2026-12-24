// The keys of the window of photos (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { ANSWERS, askedBy, letterOf, openAnswers, type KeyPress } from "./photo-keys.ts";

const press = (key: string, more: Partial<KeyPress> = {}): KeyPress => ({ key, code: `Key${key.toUpperCase()}`, repeat: false, ctrlKey: false, altKey: false, metaKey: false, ...more });

test("Y, N, U answer and C compares, with or without Caps Lock", () => {
  assert.deepEqual(["y", "N", "u", "c", "r"].map((k) => askedBy(press(k), false)), ["right", "wrong", "unsure", "compare", null]);
});

test("not a key that is held, one with Ctrl, Alt or the Windows key, nor while somebody writes", () => {
  for (const more of [{ repeat: true }, { ctrlKey: true }, { altKey: true }, { metaKey: true }]) assert.equal(askedBy(press("y", more), false), null);
  assert.equal(askedBy(press("y"), true), null);
});

test("the space bar and Enter answer nothing", () => {
  assert.equal(askedBy(press(" ", { code: "Space" }), false), null);
  assert.equal(askedBy(press("Enter", { code: "Enter" }), false), null);
});

test("a key that a keyboard program holds back is read by its place", () => {
  assert.equal(letterOf({ key: "Process", code: "KeyY" }), "Y");
});

test("the three buttons say Yes, No, Unsure and are saved as before", () => {
  assert.deepEqual(ANSWERS.map((a) => [a.label, a.key, a.id]), [["Yes", "Y", "right"], ["No", "N", "wrong"], ["Unsure", "U", "unsure"]]);
});

test("the answers open with the photos; with photos that cannot be read only Unsure is left", () => {
  assert.deepEqual(openAnswers(false, false), []); // on their way
  assert.deepEqual(openAnswers(true, false), ["right", "wrong", "unsure"]);
  assert.deepEqual(openAnswers(false, true), ["unsure"]); // nobody can say right or wrong, and the next alert must be reached
});
