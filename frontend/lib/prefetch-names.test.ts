// The names of the files a page is read ahead from (run: npm test).
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { namePrefetchFiles } from "../scripts/prefetch-names.mjs";

function site(files: string[]) {
  const out = mkdtempSync(join(tmpdir(), "prefetch-names-"));
  for (const file of files) {
    mkdirSync(dirname(join(out, file)), { recursive: true });
    writeFileSync(join(out, file), file);
  }
  const all = () =>
    readdirSync(out, { recursive: true, withFileTypes: true })
      .filter((e) => e.isFile())
      .map((e) => [join(e.parentPath, e.name).slice(out.length + 1).replaceAll("\\", "/"), readFileSync(join(e.parentPath, e.name), "utf8")])
      .sort();
  return { out, all, end: () => rmSync(out, { recursive: true }) };
}

test("a file that Windows put into folders gets the name with dots, and the folders are gone", () => {
  const s = site(["login/index.html", "login/__next._tree.txt", "login/__next.!KGF1dGgp/login.txt", "login/__next.!KGF1dGgp/login/__PAGE__.txt", "_not-found/__next._not-found/__PAGE__.txt"]);
  assert.equal(namePrefetchFiles(s.out), 3);
  assert.deepEqual(s.all(), [
    ["_not-found/__next._not-found.__PAGE__.txt", "_not-found/__next._not-found/__PAGE__.txt"],
    ["login/__next.!KGF1dGgp.login.__PAGE__.txt", "login/__next.!KGF1dGgp/login/__PAGE__.txt"],
    ["login/__next.!KGF1dGgp.login.txt", "login/__next.!KGF1dGgp/login.txt"],
    ["login/__next._tree.txt", "login/__next._tree.txt"],
    ["login/index.html", "login/index.html"],
  ]);
  assert.deepEqual(readdirSync(join(s.out, "login"), { withFileTypes: true }).filter((e) => e.isDirectory()), []);
  s.end();
});

test("names that are right already stay as they are, also the second time", () => {
  const files = ["__next.__PAGE__.txt", "login/__next.!KGF1dGgp.login.__PAGE__.txt", "_next/static/a.js"];
  const s = site(files);
  assert.equal(namePrefetchFiles(s.out), 0);
  assert.deepEqual(s.all().map(([name]) => name), [...files].sort());
  s.end();
});
