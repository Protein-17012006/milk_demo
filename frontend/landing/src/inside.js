// A look inside for the scripts that check this page: window.__shop. Nothing of the page itself uses it.
import { U } from "./three/light.js";

export function inside(page, more) {
  const { stage, light, theme, shop, director, reader, quality, route } = page;
  return {
    ...more,
    page,
    shop,
    stage,
    reader,
    theme,
    route,
    U,
    light,
    quality,
    director,
    story: director,
    list: reader.list,
    get hands() {
      return director.places.shelf.hands;
    },
    speed: 1,
    begin: performance.now(), // speed: slow motion for the film strips; 0: the clock stands still
    // hold some numbers of the light whatever the place says ({ shutter: 0.4, slats: 1 }; null: let go), to try them by hand
    force(numbers) {
      director.forced = numbers;
      director.dirty = true;
      stage.wake();
    },
    // where on the page things are, by name: "shelf.changed", "how.eye" ... (spots of the places)
    spots() {
      const out = {};
      for (const p of director.story) for (const [n, y] of Object.entries({ begins: director.from[p.id], ...p.spots() })) out[`${p.id}.${n}`] = Math.round(y);
      return out;
    },
    // a finished picture as a file, from any view and in any size: { w, h, ratio, view, set, rests, look, hide, words } (only for comparing with Blender and for the still pictures; it goes over the canvas of the page).
    // words: boxes [x, y, w, h] in this picture before which the light runs out, as on the page; without them it is as if no words stood there
    photo({ w = stage.w, h = stage.h, ratio = stage.ratio, view = null, set = null, rests = 24, look = 0, hide = [], words = null } = {}) {
      const was = [stage.w, stage.h, stage.ratio, stage.most, stage.view, stage.rests, { ...light.now }],
        quiet = [U.uQuiet.value, U.uQuietK.value],
        { parts } = page.furniture,
        { people } = director.places;
      const off = { floor: shop.floor, clear: shop.shelf.children[1], basket: shop.tray, walker: people.person?.group, ...parts },
        gone = hide.map((n) => off[n]).filter(Boolean),
        seen = gone.map((o) => o.visible);
      if (set) light.set(set);
      if (view) U.uQuiet.value = light.nowhere;
      if (words) light.quiet(words, w, h);
      U.uQuietK.value = 1;
      view ||= stage.view;
      U.uLook.value = look;
      for (const o of gone) o.visible = false;
      stage.most = stage.ratio = ratio;
      stage.rests = rests;
      stage.resize(w, h);
      stage.look(view);
      shop.stir = 3;
      for (let i = 0; i < 8; i++) stage.render();
      stage.whole();
      const c = document.createElement("canvas");
      c.width = stage.canvas.width;
      c.height = stage.canvas.height;
      const x = c.getContext("2d");
      x.fillStyle = theme.pageOf(light.now.night);
      x.fillRect(0, 0, c.width, c.height);
      x.drawImage(stage.canvas, 0, 0);
      const out = c.toDataURL("image/png");
      [U.uQuiet.value, U.uQuietK.value] = quiet;
      U.uLook.value = 0;
      gone.forEach((o, i) => {
        o.visible = seen[i];
      });
      light.set(was[6]);
      [stage.most, stage.rests] = [was[3], was[5]];
      stage.ratio = was[2];
      stage.resize(was[0], was[1]);
      stage.look(was[4]);
      stage.draw = true;
      stage.wake();
      return out;
    },
  };
}
