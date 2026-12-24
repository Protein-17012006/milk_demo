// The way in. This little script is there with the words; everything 3D is asked for after the first paint, as a chunk of its own. `Log in` works from the first moment, with or without a shelf (route.js).
import { Route } from "./route.js";
import { kind } from "./three/avif.js";

const root = document.documentElement,
  route = new Route();
// Somebody has set large letters for everything: the browser inside an Android app (Zalo, Facebook) takes the telephone's setting for its letters, and only for them. The page is written with 18 px; css/phone.css makes room
const letters = () => root.classList.toggle("larger", parseFloat(getComputedStyle(root).fontSize) > 19);
letters();
addEventListener("resize", letters);
// Further down than the first window: no empty shelf while the page loads there, no invitation beside the goods.
const deep = () => root.classList.toggle("deep", scrollY > innerHeight * 0.6);
requestAnimationFrame(deep); // (not at once: asking where the page stands makes the browser lay it out, before its style and fonts are there and once more afterwards)
addEventListener("scroll", deep, { passive: true });
// First the words are really on the screen, then the shelf is prepared. (The words, not just any first paint: while the fonts are on their way the browser may already have painted an empty page.)
const painted = new Promise((ok) => {
  try {
    new PerformanceObserver((list, o) => {
      if (!list.getEntriesByName("first-contentful-paint").length) return;
      o.disconnect();
      ok();
    }).observe({ type: "paint", buffered: true });
  } catch {
    ok();
  }
  setTimeout(ok, 900);
});
const begin = () => {
  // the chunk behind main.js is asked for together with it, not after it (build.mjs knows its name), and meanwhile the browser says which kind of pictures it reads
  for (const href of window.__ahead ?? []) document.head.append(Object.assign(document.createElement("link"), { rel: "modulepreload", href }));
  const pictures = kind();
  return import("./main.js")
    .then((m) => m.default(route, pictures))
    .catch((e) => {
      root.classList.add("still");
      console.warn("The shelf stays a picture:", e.message);
    });
};
painted.then(() => setTimeout(begin, 20));
