// The door: which light it stands in, what runs before its first paint, and that its words can be read by day and night.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { DOOR_INIT_SCRIPT, doorDark, parseDoorLight, switchTurnsTheme } from "./door.ts";

test("the light one came in wins over the theme, anything else is no light", () => {
  assert.equal(doorDark("night", false), true);
  assert.equal(doorDark("day", true), false);
  assert.equal(doorDark(null, true), true);
  assert.equal(parseDoorLight("evening"), null);
  assert.equal(parseDoorLight(null), null);
});

test("the switch always changes what is seen, and leaves the theme alone where the light alone can go", () => {
  for (const light of ["night", "day", null] as const)
    for (const theme of [true, false]) {
      const after = switchTurnsTheme(light, theme) ? !theme : theme;
      assert.notEqual(after, doorDark(light, theme), `${light}, theme ${theme}`);
    }
  assert.equal(switchTurnsTheme("night", false), false);
});

/** Runs the script of the first paint with these two stores. */
function firstPaint(session: Record<string, string>, local: Record<string, string>) {
  const store = (all: Record<string, string>) => ({ getItem: (k: string) => all[k] ?? null, removeItem: (k: string) => void delete all[k] });
  const dataset: Record<string, string> = {};
  new Function("sessionStorage", "localStorage", "document", DOOR_INIT_SCRIPT)(store(session), store(local), { documentElement: { dataset } });
  return dataset;
}

test("the light is read once, and only the two words count", () => {
  const session = { door: "night" };
  assert.deepEqual(firstPaint(session, {}), { door: "night" });
  assert.deepEqual(firstPaint(session, {}), {});
  assert.deepEqual(firstPaint({ door: "<b>" }, {}), {});
});

test("somebody logged in is known before the first paint", () => {
  const key = DOOR_INIT_SCRIPT.match(/Cognito[^"]+LastAuthUser/)?.[0] ?? "";
  assert.deepEqual(firstPaint({}, { [key]: "someone" }), { known: "" });
});

// ---- colours, from door.css
const css = readFileSync(join(import.meta.dirname, "..", "components", "auth", "door.css"), "utf8");
const colours = (start: string) => {
  const from = css.indexOf(start);
  return Object.fromEntries([...css.slice(from, css.indexOf("\n}", from)).matchAll(/--([\w-]+): (#[0-9a-f]{6});/g)].map((m) => [m[1], m[2]]));
};
const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string) => {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
};

for (const [name, c] of Object.entries({ day: colours("\n.door {"), night: colours('\n[data-door="night"] .door {') })) {
  test(`words have a contrast of 4.5, the rail and the outline of the keyboard 3 (${name})`, () => {
    const words = ["text-primary", "text-secondary", "text-muted", "danger-text"].flatMap((w) => ["shell-bg", "surface-elevated"].map((g) => [w, g, 4.5] as const));
    const shapes = ["field", "focus"].map((w) => [w, "shell-bg", 3] as const);
    const low = [...words, ...shapes].filter(([w, g, least]) => !(contrast(c[w], c[g]) >= least)).map(([w, g]) => `${w} on ${g}: ${contrast(c[w], c[g]).toFixed(2)}`);
    assert.deepEqual(low, []);
    assert.ok(["cta-bg", "cta-hover"].every((b) => contrast("#ffffff", c[b]) >= 4.5));
  });
}
