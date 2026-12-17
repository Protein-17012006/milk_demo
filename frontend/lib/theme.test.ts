import assert from "node:assert/strict";
import { test } from "node:test";
import {
  THEME_INIT_SCRIPT,
  THEME_KEY,
  followsTheme,
  parseThemeChoice,
  resolveDark,
  toggledChoice,
} from "./theme.ts";

test("a stored value that is not light or dark follows the system", () => {
  assert.equal(parseThemeChoice("light"), "light");
  assert.equal(parseThemeChoice("dark"), "dark");
  assert.equal(parseThemeChoice("system"), "system");
  assert.equal(parseThemeChoice(null), "system");
  assert.equal(parseThemeChoice(undefined), "system");
  assert.equal(parseThemeChoice("Dark"), "system");
});

test("the user's choice wins over the system", () => {
  assert.equal(resolveDark("dark", false), true);
  assert.equal(resolveDark("light", true), false);
  assert.equal(resolveDark("system", true), true);
  assert.equal(resolveDark("system", false), false);
});

test("the landing page keeps its own colours", () => {
  assert.equal(followsTheme("/"), false);
  assert.equal(followsTheme(null), false);
  assert.equal(followsTheme("/home/"), true);
  assert.equal(followsTheme("/login/"), true);
});

test("the toggle stores the opposite of what is shown", () => {
  assert.equal(toggledChoice(true), "light");
  assert.equal(toggledChoice(false), "dark");
});

test("the first-paint script reads the same key and skips the landing page", () => {
  assert.ok(THEME_INIT_SCRIPT.includes(`"${THEME_KEY}"`));
  assert.ok(THEME_INIT_SCRIPT.includes('p==="/"'));
});
