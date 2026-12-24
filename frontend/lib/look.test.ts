// The look of the site, checked: text and buttons stay readable in both themes, and copies of what components/ui
// offers only become fewer (design 2026-12-23-website-tidy, section 5).
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const ROOT = join(import.meta.dirname, "..");
const css = readFileSync(join(ROOT, "app", "globals.css"), "utf8");

type Rgba = [number, number, number, number];

function tokens(selector: string): Record<string, string> {
  const start = css.indexOf(`\n${selector} {`);
  const block = css.slice(start, css.indexOf("\n}", start));
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
}

function rgba(value: string): Rgba {
  if (value.startsWith("#")) {
    const n = parseInt(value.slice(1), 16);
    return [n >> 16, (n >> 8) & 255, n & 255, 1];
  }
  const [r, g, b, a = "1"] = value.replace(/^rgba?\(|\)$/g, "").split(",");
  return [Number(r), Number(g), Number(b), Number(a)];
}

/** What a colour looks like over an opaque one. */
const over = ([r, g, b, a]: Rgba, under: Rgba): Rgba => [
  r * a + under[0] * (1 - a),
  g * a + under[1] * (1 - a),
  b * a + under[2] * (1 - a),
  1,
];

function luminance([r, g, b]: Rgba): number {
  const [x, y, z] = [r, g, b].map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
  return 0.2126 * x + 0.7152 * y + 0.0722 * z;
}

function contrast(text: Rgba, ground: Rgba): number {
  const [a, b] = [luminance(over(text, ground)), luminance(ground)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}

const light = tokens(":root");
const dark = { ...light, ...tokens(".dark") };

for (const [theme, t] of Object.entries({ light, dark })) {
  test(`text and buttons keep a contrast of 4.5 (${theme})`, () => {
    const canvas = rgba(t["canvas-bg"]);
    const on = (name: string) => over(rgba(t[name]), canvas);
    const pairs: [string, Rgba, Rgba][] = [
      ...["canvas-bg", "shell-bg", "surface-subtle", "surface-elevated"].flatMap((ground) =>
        ["text-primary", "text-secondary", "text-muted"].map(
          (text): [string, Rgba, Rgba] => [`${text} on ${ground}`, rgba(t[text]), on(ground)]
        )
      ),
      ["text-secondary on surface-pill", rgba(t["text-secondary"]), on("surface-pill")],
      ["text-muted on surface-pill", rgba(t["text-muted"]), on("surface-pill")],
      ...["cta-bg", "cta-hover", "cta-active"].map((b): [string, Rgba, Rgba] => [`white on ${b}`, [255, 255, 255, 1], on(b)]),
      ["white on none", [255, 255, 255, 1], on("none")],
      ["white on count", [255, 255, 255, 1], on("count")],
      // the lamp at its brightest: names, numbers and states stand beside the goods
      ...["text-primary", "text-secondary", "text-muted", "out", "low"].map((text): [string, Rgba, Rgba] => [`${text} on lamp`, rgba(t[text]), on("lamp")]),
      ["paper-ink on paper", rgba(t["paper-ink"]), on("paper")],
      ["paper-soft on paper", rgba(t["paper-soft"]), on("paper")],
      ["cta-soft-text on cta-soft-bg", rgba(t["cta-soft-text"]), on("cta-soft-bg")],
      ["danger-text on danger-bg", rgba(t["danger-text"]), on("danger-bg")],
      ["success-text on success-bg", rgba(t["success-text"]), on("success-bg")],
    ];
    const low = pairs.filter(([, a, b]) => contrast(a, b) < 4.5).map(([name, a, b]) => `${name}: ${contrast(a, b).toFixed(2)}`);
    assert.deepEqual(low, []);
  });
}

/** Every page and component file outside components/ui, which is where the shared parts are. */
function screens(dir: string): string[] {
  return readdirSync(join(ROOT, dir), { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? screens(join(dir, e.name)) : e.name.endsWith(".tsx") ? [join(dir, e.name)] : []
  );
}

function copies(pattern: RegExp): number {
  const files = ["app", "components"].flatMap(screens).filter((f) => !f.includes(join("components", "ui")));
  return files.reduce((n, f) => n + (readFileSync(join(ROOT, f), "utf8").match(pattern)?.length ?? 0), 0);
}

// Lower these when a page takes the shared parts. They never go up: use text-note, text-body, text-title, text-page or
// text-number, and <Button kind="main">.
const TYPED_SIZES = 60;
const ORANGE_BUTTONS = 7;

test("typed text sizes and hand-made orange buttons only become fewer", () => {
  assert.equal(copies(/text-\[[\d.]+px\]/g), TYPED_SIZES);
  assert.equal(copies(/\bbg-\[var\(--cta-bg\)\](?!\/)/g), ORANGE_BUTTONS);
});
