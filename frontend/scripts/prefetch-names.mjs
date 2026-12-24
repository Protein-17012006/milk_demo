// The files a page is read ahead from, under the names the browser asks for. On Windows `next build` writes
// login/__next.!KGF1dGgp/login/__PAGE__.txt, because Next.js 16.4 turns only the "/" of a segment's path into a dot, and the
// browser asks for login/__next.!KGF1dGgp.login.__PAGE__.txt. That is a 404 for each page of the menu, and the page is read
// only once it is pressed. On other systems the names are right and nothing is moved.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** out: the exported site. Returns how many files got their name. */
export function namePrefetchFiles(out) {
  const folders = fs.readdirSync(out, { recursive: true, withFileTypes: true }).filter((e) => e.isDirectory() && e.name.startsWith("__next."));
  let named = 0;
  for (const { parentPath, name } of folders) {
    const folder = path.join(parentPath, name);
    for (const file of fs.readdirSync(folder, { recursive: true, withFileTypes: true }).filter((e) => e.isFile())) {
      const from = path.join(file.parentPath, file.name);
      fs.renameSync(from, [folder, ...path.relative(folder, from).split(path.sep)].join("."));
      named += 1;
    }
    fs.rmSync(folder, { recursive: true }); // empty by now
  }
  return named;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "out");
  const named = namePrefetchFiles(out);
  if (named > 0) console.log(`Read ahead: ${named} files in out got the name the browser asks for`);
}
