// The shelf: entry.js calls this once the words are on the screen, with the door (route.js). The words are already there; the shelf comes to life when the picture is ready. What belongs to one part of the page is not in here but in places/: how it hangs together is README.md.
import * as THREE from "three";
import { Stage } from "./three/stage.js";
import { Light, wordBoxes, U } from "./three/light.js";
import { Kit } from "./three/assets.js";
import { thingMaterial } from "./three/materials.js";
import { Quality } from "./three/quality.js";
import { Shop, Lights } from "./shop.js";
import { Reader } from "./reading.js";
import { List } from "./list.js";
import { Theme } from "./theme.js";
import { makeViews, isNarrow } from "./views.js";
import { rehearse, Quiet, turn, shown } from "./rehearse.js";
import { Director } from "./director.js";
import { Furniture } from "./furniture.js";
import { PLACES } from "./places/index.js";
import { inside } from "./inside.js";

const $ = (q) => document.querySelector(q),
  root = document.documentElement,
  less = matchMedia("(prefers-reduced-motion: reduce)");
// Without the live shelf the page shows its still picture, with the numbers that are printed in the page.
const rows = [...document.querySelectorAll(".rows [data-row]")],
  printed = rows.map((el) => [el.dataset.state, el.querySelector(".n").innerHTML]);
// the wall switch without a picture that turns with it: at once, css/still.css makes it soft
const plainly = (theme) => {
  theme.onMove = () => {
    theme.x = theme.dark ? 1 : 0;
    theme.apply();
  };
};
const showStill = () => {
  root.classList.add("still");
  if (!root.classList.contains("read"))
    rows.forEach((el, k) => {
      [el.dataset.state, el.querySelector(".n").innerHTML] = printed[k];
    });
};

// Without a live shelf every place shows its still form: css does most of it, still({ route, theme }) of its module the rest. `Log in` in the corner as beside the living one (director.js, header); not on a phone, there the words pass under it
const stills = (route, theme) => {
  const again = $(".login-again"),
    first = $(".intro .button"),
    end = $(".closing .big"),
    corner = () => again.classList.toggle("on", !isNarrow() && !route.step && first.getBoundingClientRect().bottom <= 8 && (end.getBoundingClientRect().top > innerHeight * 0.8 || document.activeElement === again));
  for (const n of ["scroll", "resize"]) addEventListener(n, corner, { passive: true });
  route.hear.add(corner);
  corner();
  for (const d of PLACES)
    d.load?.()
      .then((m) => m.still?.({ route, theme }))
      .catch(() => {});
};

// The packs: inside this one file as text, or beside the page as files of their own (window.__packs says where), in the kind this browser reads (three/avif.js).
let pictures = "";
const packs = async (name) => {
  if (window.__packs) return window.__packs + name + (await pictures) + ".bin";
  const e = document.getElementById("goi-" + name);
  return "data:application/octet-stream;base64," + e.textContent.trim();
};
const marked = {},
  mark = (n) => {
    marked[n] = Math.round(performance.now());
  };

async function start(route, kind) {
  pictures = kind;
  const slow = setTimeout(showStill, 6000),
    holder = $(".stage"),
    stage = new Stage(holder.querySelector("canvas")),
    quality = new Quality(stage);
  mark("stage");
  if (!quality.step.live) {
    clearTimeout(slow);
    showStill();
    root.dataset.quality = "still";
    const theme = new Theme($(".switch"));
    plainly(theme);
    stills(route, theme);
    window.__shop = { stage, quality, route, theme, readyAt: performance.now(), marked };
    return;
  }
  // The first pack goes on its way before anything else: the work below keeps the page busy, and until it is done nothing could be asked for. (Not before this point: a machine that gets the still picture needs no pack.)
  let narrow = isNarrow();
  const kits = new Map([[narrow, new Kit(packs, narrow)]]);
  kits.get(narrow).pack("first").catch(() => {}); // (whoever waits for it below hears of it)
  await turn();
  const light = new Light(stage.gl),
    theme = new Theme($(".switch")),
    rehearsed = scrollY > 0 ? null : rehearse(),
    shop = new Shop(stage),
    svg = $(".marks"),
    strip = $(".strip"),
    live = $(".announce");
  // The first drawings of words and marks (rehearse.js) hold every picture of the browser for 0.15 to 0.3 s, three times. Behind the still picture nobody sees that; whoever is scrolling already would. For him they stop, and come in a quiet moment
  let hurried = !rehearsed;
  if (rehearsed)
    addEventListener(
      "scroll",
      () => {
        if (stage.ready) return;
        hurried = true;
        rehearsed();
      },
      { once: true, passive: true },
    );
  light.now.night = theme.x;
  const reader = new Reader(shop, { svg, list: new List($(".rows"), $(".cells")), led: $(".led") }),
    lights = new Lights(shop, light);
  // what every place gets (places/place.js). onReading: f(result, words) after every reading and whenever its time has another name
  const page = {
    stage,
    light,
    theme,
    quality,
    shop,
    reader,
    route,
    svg,
    holder,
    views: null,
    glow: thingMaterial.glow.value,
    onReading: new Set(),
    onPhoto: new Set(), // f() when "What changed" has a new photo: it can come long after its reading
    say: (t) => {
      live.textContent = "";
      requestAnimationFrame(() => {
        live.textContent = t;
      });
    },
  };
  page.furniture = new Furniture(page);
  const director = new Director(page, PLACES),
    { shelf } = director.places;
  page.quiet = quality.quiet = new Quiet(
    () => stage.ready && !stage.lost && !reader.busy && reader.due === Infinity && !shop.opening && shop.still && !theme.moving && !director.moving,
  );
  const calm = () => shop.setCalm(less.matches || stage.weak);
  calm();
  less.addEventListener("change", calm);
  const need = async (n) => {
    if (!kits.has(n)) kits.set(n, new Kit(packs, n));
    const kit = kits.get(n);
    return (kit.ready ??= kit.first(light, stage.anisotropy));
  };

  // ---- the shelf is filled: at the start, and again when the window changes between the two arrangements
  const fill = () => {
    shop.build(narrow, page.kit, quality.shade, quality.cache);
    director.attach();
    shelf.fill(narrow);
  };
  // the column of the words: beside it the picture has its place. Behind the door the words of the first screen are gone, there it is the form's
  const column = () => [".reading", ".door .step"].map((q) => $(q).getBoundingClientRect()).reduce((a, r) => (a.width > 0 ? a : r));
  const measure = () => {
    const n = isNarrow();
    if (n !== narrow) {
      need(n).then((k) => {
        if (isNarrow() !== n || n === narrow) return;
        page.kit = k;
        narrow = n;
        reader.stop();
        fill();
        measure();
        if (director.free ?? true) reader.soon(400);
        else shelf.settled(); /* further down nobody sees it: the numbers must be there at once */
      });
      if (!page.views) return;
    }
    const r = holder.getBoundingClientRect(),
      low = narrow ? strip.offsetHeight : 0;
    shelf.hasten(); // (rush alone left the list empty for good: the first reading only begins in an opening that nobody has hurried)
    stage.resize(r.width, r.height);
    const views = (page.views = makeViews(r.width, r.height, shop.layout, column(), low));
    stage.look(stage.view || views.shelf);
    director.measure(true);
    if (scrollY < innerHeight * 0.3 || !light.f) words(r);
    stage.draw = true;
    stage.wake();
  };
  // Where the words of this place stand: there the counter and the wall stay plain. They move with the page, so the list is made again when a place begins and when the scrolling rests.
  let calmer;
  const calmWords = () => {
      // (at the door nothing keeps the light off: the still picture behind the real form was taken without words, and that is where this one goes)
      const r = stage.canvas.getBoundingClientRect(); // (the canvas, not its frame: on a telephone the closing makes it longer than that)
      light.quiet(route.step ? [] : wordBoxes(stage.canvas, director.place === "shelf"), r.width, r.height, !shop.calm);
      stage.draw = true;
      stage.wake();
    },
    later = (ms) => {
      clearTimeout(calmer);
      calmer = setTimeout(calmWords, ms);
    };
  // The window of the shop is placed for this size of the page: its light begins right of the words and never runs under them. Behind them the counter stays the plain page colour.
  let atDoor = false; // found while the form stood there instead of the first screen: then once more when the door closes
  const words = (r = holder.getBoundingClientRect()) => {
    const list = wordBoxes(holder);
    atDoor = !!route.step;
    U.uView.value.w = narrow ? 0 : 1;
    light.fit(
      page.views.shelf,
      r.height,
      shop.layout.floor,
      list.map((b) => b.map(Math.round)),
      narrow,
    );
    light.quiet(list, r.width, r.height);
  };

  // ---- light, first pack, first picture
  light.onLamp = (v) => {
    page.glow.y = v;
  };
  quality.open(light);
  // The canvas gets its size before the card begins to translate programs. Afterwards the browser waits for the card with it, and the page stands still for 0.3 to 0.4 s
  const frame = holder.getBoundingClientRect();
  stage.resize(frame.width, frame.height);
  const programs = stage.gl.compileAsync(quality.sample(theme.dark), stage.camera).then(() => mark("programs"));
  page.kit = await need(narrow);
  mark("packs");
  void programs;
  stage.passes.push(() => lights.draw());
  stage.onLight = () => !stage.other && lights.due; // (while another scene stands in place of the shop nobody counts its light: it would be due for ever, and the page would draw without end)
  stage.settle = () => lights.settle();
  await turn();
  fill();
  await turn();
  const again = root.classList.contains("again");
  if (again) shelf.settled();
  theme.onMove = () => stage.wake();
  theme.onDraw = () => {
    stage.draw = true;
  };
  // Another step of quality: the same things with new programs. They are translated beside the running picture, then all change at once.
  quality.onChange = async () => {
    const { kit } = page;
    kit.materials();
    const s = new THREE.Scene(),
      m = new THREE.BufferGeometry();
    for (const o of [...Object.values(kit.prints), kit.cap, kit.fixed, kit.clear, kit.pusher, kit.carton, kit.wire, kit.page]) s.add(new THREE.Mesh(m, o));
    await Promise.all([stage.gl.compileAsync(s, stage.camera), stage.gl.compileAsync(quality.cache.scene, stage.eye)]).catch(() => {});
    shop.redress(kit, quality.shade, quality.cache);
    director.redress();
    stage.draw = true;
    stage.wake();
  };
  quality.onStill = () => {
    stage.asleep = true;
    stage.lost = true;
    showStill();
    theme.wear(null);
    plainly(theme);
    stills(route, theme);
    window.__shop.readyAt ??= performance.now();
  };
  quality.stir = () => {
    shop.stir = 2;
  };
  stage.onPace = (gap) => quality.watch(gap);
  stage.onBegin = () => quality.begin();
  stage.onEnd = () => quality.end();
  stage.view = null;
  measure();
  if (scrollY > innerHeight * 0.1) director.ahead(); // somebody goes down before the shelf lives: while its programs are translated, the network can bring what comes next
  addEventListener("resize", measure);
  route.hear.add((step) => {
    if (!step && atDoor) measure();
  });
  route.want = () => director.fetch("door").then(() => director.need(director.places.door));
  // the page grows when something is written into the log: the places below move along
  new ResizeObserver(() => {
    director.measure();
    stage.wake();
  }).observe($("main"));
  // a place may give the picture another size (the closing on the phone): then it is measured like a new window
  new ResizeObserver(([{ contentRect: r }]) => {
    if (r.width && (Math.abs(r.width - stage.w) > 0.5 || Math.abs(r.height - stage.h) > 0.5)) measure();
  }).observe(holder);
  addEventListener(
    "scroll",
    () => {
      stage.wake();
      if (director.place) later(140);
    },
    { passive: true },
  );
  director.onPlace = () => later(800);
  page.recount = calmWords; // for whoever gives the picture another height (tall.js): the map of the words belongs to the old one

  // ---- every picture: the theme, the director (who has the say, what time is it there), the goods, the director again (view, light, drawings), the reading
  stage.onFrame = (dt, now) => {
    dt *= window.__shop.speed;
    const a = theme.step(dt),
      b = director.before(dt, now),
      c = shop.step(dt),
      d = director.after(dt, now),
      e = reader.step(dt, now);
    return a || b || c || d || e;
  };
  window.__shop = inside(page, { lights, marked, words });

  // The words are on screen; the shelf comes when it can be drawn without a hitch.
  // The graphics are taken away: usually for a moment, so the page keeps its length and shows the still picture in the place of the live one (.lost). After some seconds it is a page without a shelf (.still).
  // The third time within ten minutes it is this machine that does not bear the live picture (a card that hangs, a driver that restarts): then the page asks nothing more of the card and keeps its still pictures for this visit.
  let gone,
    at = 0;
  const losses = [];
  stage.onLost = () => {
    losses.push(performance.now());
    at = scrollY;
    root.classList.add("lost");
    clearTimeout(gone);
    gone = setTimeout(showStill, 6000);
  };
  stage.onBack = () => {
    clearTimeout(gone);
    if (losses.filter((t) => performance.now() - t < 6e5).length > 2) {
      root.classList.remove("lost");
      light.renew(); // (what was made before belongs to nobody any more: nobody may give it back)
      quality.to("still");
      return;
    }
    const short = root.classList.contains("still");
    root.classList.remove("lost", "still");
    if (short && !route.step) scrollTo({ top: at, behavior: "instant" });
    quality.renew();
    light.renew();
    shop.stir = 9;
    director.renew();
    measure();
    later(200);
  };
  mark("built");
  const { eye } = stage;
  await stage.prepare([[quality.cache.scene, eye], [light.scene, eye], [light.scene2, eye], ...(quality.shade ? [[quality.shade.scene, eye]] : [])]);
  mark("translated");
  await page.kit.upload(stage.gl, () => scrollY > 0); // (not sooner: while the card translates, the first picture that is sent to it keeps the page waiting until it has finished, 0.3 s)
  clearTimeout(slow);
  await director.fetch(route.step ? "door" : director.placeAt(scrollY));
  const near = !route.step && director.placeAt(scrollY) === "shelf" && holder.getBoundingClientRect().top < innerHeight;
  shop.stir = 9;
  if (scrollY > 0) await shown(); // the first drawing takes the page 20 to 30 ms: for somebody who scrolls it gets a picture of its own
  stage.render();
  if (scrollY > 0) await shown();
  await quality.first();
  mark("first");
  if (stage.lost) return;
  if (near && !shop.calm && !again) shelf.open(); // everything has been drawn once behind the still picture with all the goods in full light; now the clock starts
  root.classList.remove("still");
  root.classList.add("awake");
  window.__shop.readyAt = performance.now();
  stage.ready = true;
  if (near && shop.calm && !again) reader.begin();
  if (!near && !again && !route.step && director.placeAt(scrollY) === "shelf") shelf.settled(); // the shelf lies below the window (a laptop at 400 %): nobody would see an opening, and without one nothing was ever read: the list stayed empty
  stage.wake();
  setTimeout(() => rehearsed?.(), 60);
  if (hurried)
    page.quiet.add(async () => {
      const end = rehearse();
      await new Promise((ok) => setTimeout(ok, 500));
      end();
    });
  setTimeout(() => director.idle(page.quiet), 2400);
}
export default (route, kind) =>
  start(route, kind).catch((e) => {
    showStill();
    console.warn("The shelf stays a picture:", e.message);
  });
