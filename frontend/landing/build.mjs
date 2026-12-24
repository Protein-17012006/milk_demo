// Builds the landing page: node landing/build.mjs puts it at the front of the exported site (out/index.html, its files in out/landing/); --dev puts it into public/landing/ for `npm run dev`.
// It is a page of its own beside the ones Next.js makes: plain html, css and three.js, cut into chunks so that the first screen waits for nothing that belongs further down.
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build, transform } from "esbuild";
import { WITH_BOX } from "./src/config.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url)),
  dev = process.argv.includes("--dev"),
  SITE = path.join(HERE, dev ? "../public/landing" : "../out"), // where index.html goes
  FILES = dev ? SITE : path.join(SITE, "landing"), // and everything it loads, always at the address /landing/
  AT = "/landing/",
  ASSETS = path.join(HERE, "assets"),
  src = (f) => path.join(HERE, "src", f);

// The pictures, packs and letters are not in git yet (README.md): without them there is no page to build.
function missing() {
  const lacks = ["packs", "img", "img/door", "fonts"].filter((d) => !fs.existsSync(path.join(ASSETS, d)) || !fs.readdirSync(path.join(ASSETS, d)).length);
  return lacks.length ? `The landing page cannot be built: ${lacks.map((d) => `landing/assets/${d}`).join(", ")} ${lacks.length > 1 ? "are" : "is"} not there (landing/README.md says where they come from).` : "";
}

// Shorter shader texts: comments and spare blanks go. Every template marked /* glsl */, except in shop-light.js (three/glsl.js looks for lines in it).
const shorter = (t) =>
  t
    .replace(/\/\/[^\n]*/g, "")
    .replace(/[ \t]+/g, " ")
    .replace(/ ?([=+\-*/<>?:;,(){}&|]) ?/g, (m, c) => (/[$`]/.test(m) ? m : c))
    .replace(/\n\s*\n+/g, "\n")
    .replace(/\n (?=[^#])/g, "\n");
const tighter = (s) => s.replace(/\/\* glsl \*\/ `((?:[^`\\]|\\.)*)`/g, (_, t) => "`" + shorter(t) + "`");

// What comes later by import() uses the same three.js as the first screen. If esbuild may choose, it cuts that into small chunks of their own, which pack worse.
// All of it comes after main.js anyway, so it says so here: then everything of the first screen stays in one chunk.
const source = {
  name: "source",
  setup(b) {
    const late = new Set(),
      file = (f) => path.normalize(f).toLowerCase();
    b.onResolve({ filter: /^\.\.?\// }, (a) => {
      if (a.kind === "dynamic-import" && !/[\\/]main\.js$/.test(a.path)) late.add(file(path.resolve(a.resolveDir, a.path)));
      return null;
    });
    b.onLoad({ filter: /[\\/]landing[\\/]src[\\/].*\.js$/ }, (a) => {
      const later = late.has(file(a.path)),
        text = fs.readFileSync(a.path, "utf8"),
        glsl = !dev && text.includes("/* glsl */") && !a.path.endsWith("shop-light.js");
      if (!later && !glsl) return null;
      const up = path.relative(path.dirname(a.path), src("main.js")).replace(/\\/g, "/"),
        s = glsl ? tighter(text) : text;
      return { contents: later ? `${s}\nimport "${up.startsWith(".") ? up : "./" + up}";\n` : s, loader: "js", resolveDir: path.dirname(a.path) };
    });
  },
};

async function main() {
  const lacks = missing();
  if (lacks) {
    if (!dev) throw new Error(lacks);
    console.warn(`${lacks} The other pages work without it.`);
    return;
  }
  if (!dev && !fs.existsSync(path.join(SITE, "index.html"))) throw new Error("There is no out/ to put the landing page into: npm run build makes the site first.");
  fs.rmSync(FILES, { recursive: true, force: true });
  fs.mkdirSync(FILES, { recursive: true });
  const common = { bundle: true, minify: !dev, sourcemap: dev, logLevel: "warning", target: "es2022", outdir: FILES, metafile: true, entryNames: "[name]-[hash]", chunkNames: "[name]-[hash]", assetNames: "[name]-[hash]" };
  const named = (made, entry) => path.basename(Object.keys(made.metafile.outputs).find((f) => made.metafile.outputs[f].entryPoint?.endsWith(entry)));

  const script = await build({ ...common, entryPoints: { landing: src("entry.js") }, format: "esm", splitting: true, plugins: [source] });
  const style = await build({ ...common, entryPoints: { landing: src("style.css") }, loader: { ".woff2": "file", ".webp": "file", ".avif": "file" } });

  // Which scripts the first screen waits for beside main.js: entry.js asks for them together with it, not one after the other.
  const outs = Object.fromEntries(Object.entries(script.metafile.outputs).map(([f, o]) => [path.basename(f), o])),
    reach = (f, seen = new Set()) => {
      if (seen.has(f)) return seen;
      seen.add(f);
      for (const i of outs[f].imports) if (i.kind === "import-statement") reach(path.basename(i.path), seen);
      return seen;
    },
    enter = named(script, "src/entry.js"),
    first = named(script, "src/main.js"),
    had = reach(enter),
    ahead = [...reach(first)].filter((f) => f !== first && !had.has(f)).map((f) => AT + f);

  // The packs lie in a folder named after what is in them: an old script never opens a new pack.
  const packs = fs.readdirSync(path.join(ASSETS, "packs")).filter((f) => f.endsWith(".bin")),
    sum = createHash("sha256");
  for (const f of packs) sum.update(f).update(fs.readFileSync(path.join(ASSETS, "packs", f)));
  const folder = `packs-${sum.digest("hex").slice(0, 8)}`;
  fs.mkdirSync(path.join(FILES, folder));
  for (const f of packs) fs.copyFileSync(path.join(ASSETS, "packs", f), path.join(FILES, folder, f));

  // where the Cognito library keeps who logged in last in this browser (the same key as in lib/auth.tsx)
  const { code } = await transform(fs.readFileSync(path.join(HERE, "../lib/config.ts"), "utf8"), { loader: "ts" }),
    { AWS_CONFIG } = await import(`data:text/javascript,${encodeURIComponent(code)}`);
  const html = fs
    .readFileSync(path.join(HERE, "index.html"), "utf8")
    .replace(/ *<button type="button" class="box-step">.*?<\/button>\n/, (button) => (WITH_BOX ? button : ""))
    .replaceAll("__LAST_USER__", `CognitoIdentityServiceProvider.${AWS_CONFIG.cognitoClientId}.LastAuthUser`)
    .replace("<!--STYLE-->", () => `<link rel="stylesheet" href="${AT}${named(style, "src/style.css")}">`)
    .replace("<!--SCRIPT-->", () => `<script>window.__packs = "${AT}${folder}/"; window.__ahead = ${JSON.stringify(ahead)};</script><script type="module" src="${AT}${enter}"></script>`);
  fs.writeFileSync(path.join(SITE, "index.html"), html);
  console.log(`Landing page: ${path.relative(process.cwd(), path.join(SITE, "index.html"))}, ${fs.readdirSync(FILES, { recursive: true }).length} files in ${path.relative(process.cwd(), FILES)}`);
}

main().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
