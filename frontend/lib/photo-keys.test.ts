// The keys of the window of photos (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { askedBy, letterOf, openAnswers, type KeyPress } from "./photo-keys.ts";

const press = (key: string, more: Partial<KeyPress> = {}): KeyPress => ({ key, code: `Key${key.toUpperCase()}`, repeat: false, ctrlKey: false, altKey: false, metaKey: false, ...more });

test("R, W, U answer and C compares, with or without Caps Lock", () => {
  assert.deepEqual(["r", "W", "u", "c", "x"].map((k) => askedBy(press(k), false)), ["right", "wrong", "unsure", "compare", null]);
});

test("not a key that is held, one with Ctrl, Alt or the Windows key, nor while somebody writes", () => {
  for (const more of [{ repeat: true }, { ctrlKey: true }, { altKey: true }, { metaKey: true }]) assert.equal(askedBy(press("r", more), false), null);
  assert.equal(askedBy(press("r"), true), null);
});

test("the space bar and Enter answer nothing", () => {
  assert.equal(askedBy(press(" ", { code: "Space" }), false), null);
  assert.equal(askedBy(press("Enter", { code: "Enter" }), false), null);
});

test("a keyboard program for Vietnamese does not take W away", () => {
  assert.equal(letterOf({ key: "ư", code: "" }), "W");
  assert.equal(letterOf({ key: "Process", code: "KeyR" }), "R");
});

test("the answers open with the photos; with photos that cannot be read only Unsure is left", () => {
  assert.deepEqual(openAnswers(false, false), []); // on their way
  assert.deepEqual(openAnswers(true, false), ["right", "wrong", "unsure"]);
  assert.deepEqual(openAnswers(false, true), ["unsure"]); // nobody can say right or wrong, and the next alert must be reached
});
