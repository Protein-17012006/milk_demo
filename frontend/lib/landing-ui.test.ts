// The words of the front page (landing/): no claim a number or a quote would carry, no promise that every face is blurred, and the theme and the way in of the site itself.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { STATES } from "../landing/src/model.js";
import { passwordRules } from "./auth-ui.ts";
import { DARK_QUERY, THEME_KEY } from "./theme.ts";

const LANDING = join(import.meta.dirname, "..", "landing");
const html = readFileSync(join(LANDING, "index.html"), "utf8");
const sources = readdirSync(join(LANDING, "src"), { recursive: true, encoding: "utf8" })
  .filter((name) => name.endsWith(".js"))
  .map((name) => readFileSync(join(LANDING, "src", name), "utf8"));

const PILOT = "The pilot read a real shelf in one shop in November and December 2026.";

/** What a visitor sees or hears of the page as it is printed: texts, labels, the title and the description. */
const printed = (page: string): string => {
  const words = page.replace(/<!--[\s\S]*?-->/g, "").replace(/<(script|svg)\b[\s\S]*?<\/\1>/g, " ");
  const spoken = [...words.matchAll(/\b(?:aria-label|title|alt|content)="([^"]*)"/g)].map((m) => m[1]).filter((t) => !/^width=/.test(t));
  return [...spoken, words.replace(/<[^>]+>/g, " ")].join(" ").replace(/&amp;/g, "&").replace(/\s+/g, " ");
};
/** The counts of the drawn shelf, beside the pictures of its goods. */
const withoutCounts = (page: string): string => page.replace(/<b class="n"[^>]*>.*?<\/b>/g, "");
/** The sentences the scripts write: texts of three words and more, the fixed part of those with a number in them. */
const written = sources
  .flatMap((code) => code.split("\n").filter((line) => !/^\s*\/\//.test(line)))
  .flatMap((line) => [...line.replace(/\s\/\/ .*$/, "").matchAll(/(["`])((?:(?!\1)[^\\]|\\.)*)\1/g)].map((m) => m[2].replace(/\$\{[^}]*\}/g, "")))
  .filter((text) => /^[A-Z][a-z]*( [\w%,.:'“”★-]+){2,}[.!?]?$/.test(text));

test("the front page makes no claim a number or a quote would carry", () => {
  const page = printed(withoutCounts(html));
  assert.ok(page.includes(PILOT));
  assert.doesNotMatch(page.replace(PILOT, ""), /\d/);
  assert.ok(written.length > 10, "the sentences in the scripts were found");
  for (const text of [page, ...written]) {
    assert.doesNotMatch(text, /[%"“”★]/);
    assert.doesNotMatch(text, /every face|all faces|\bstudy\b|nothing you type/i);
  }
  const rules = passwordRules("").map((rule) => rule.text); // drawn in the place of the real sign-up form, no claim
  for (const text of written) if (!rules.includes(text)) assert.doesNotMatch(text, /\d/, text);
});

test("the four stock states are all told, in the agreed order", () => {
  assert.deepEqual(Object.values(STATES).map(({ word, says }) => [word, says]), [
    ["In stock", "There are units on the shelf."],
    ["Low", "Almost gone."],
    ["Out of stock", "None left."],
    ["Not in view", "The camera cannot see that place, so we do not guess."],
  ]);
});

test("the words are the agreed ones", () => {
  const page = printed(html);
  assert.ok(page.includes("What is on the shelf, and what has run out"));
  assert.ok(page.includes("It is a pilot."));
  const how = html.slice(html.indexOf('<section class="how"'), html.indexOf('<section class="people"'));
  assert.equal([...how.matchAll(/<h3>/g)].length, 3);
  assert.match(html, /<h2>People in the picture<\/h2>/);
  assert.match(page, /It can still miss someone, so pictures stay private/);
});

test("the theme is the one of the whole site", () => {
  assert.ok(html.includes(`stored("${THEME_KEY}")`));
  assert.ok(html.includes(`matchMedia("${DARK_QUERY}")`));
  assert.match(readFileSync(join(LANDING, "src", "theme.js"), "utf8"), new RegExp(`KEY = "${THEME_KEY}"`));
});

test("every way in is a plain link to a page of the site", () => {
  const links = [...html.matchAll(/<a\b[^>]*\bhref="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(new Set(links.filter((l) => !l.startsWith("#"))), new Set(["/login/", "/register/"]));
  for (const page of ["login", "register", "(dashboard)/dashboard"])
    assert.ok([join("(auth)", page), page].some((p) => existsSync(join(LANDING, "..", "app", p, "page.tsx"))), page);
  assert.doesNotMatch(html, /<form|<input/);
});

test("the drawing of log in and sign up says what the real forms say", () => {
  const drawn = readFileSync(join(LANDING, "src", "door-way.js"), "utf8");
  const real = ["LoginView", "RegisterView"].map((name) => readFileSync(join(LANDING, "..", "components", "auth", `${name}.tsx`), "utf8")).join("\n");
  for (const { text } of passwordRules("")) assert.ok(drawn.includes(`"${text}"`), text);
  for (const text of ["Log in", "Create an account", "An administrator approves each new account.", "Email", "Password", "Forgot your password?", "No account yet?", "Sign up", "Already have an account?"]) {
    assert.ok(drawn.includes(text), `drawn: ${text}`);
    assert.ok(real.includes(text), `real: ${text}`);
  }
});

test("nothing is asked of another host", () => {
  for (const text of [html, ...sources, ...readdirSync(join(LANDING, "src", "css")).map((f) => readFileSync(join(LANDING, "src", "css", f), "utf8"))])
    assert.doesNotMatch(text.replaceAll("http://www.w3.org/2000/svg", ""), /["'(`]\s*(https?:)?\/\/[a-z]/i);
});
