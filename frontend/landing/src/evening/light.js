// The light of the closing and of the log in page, on top of shop-light.js (passed in as A, nothing in it is changed).
//   const m = doorMoment(A, closing, fit, narrow);      // closing: a Closing of dong-cua.js (or the same names as plain numbers); fit: A.fit(...) of the first screen; m: the same object as A.moment(...) gives
//   uniforms: A.uniformsOf(m, floor, false), then uSlat = SLAT (see below) and the four numbers of the telephone's light
// What is different from the rest of the page:
//   1. the page colour goes through a blue hour, and the light of the room with it          2. the sun keeps its strength while the room gets dark (that is what makes the slats of light)
//   3. the shop window slides along its wall while we fly here, so that the sun meets the goods    4. street light and car are stronger in the dark    5. finer slats
import { WINDOW_Z, mix } from "./evening.js";

export const SLAT = [0.46, 0.13];   // height of a slat, of a slit (46 and 13 mm). In SUN_GLSL these are the constants SLAT_H and SLIT_H: make them a uniform vec2, 0.80 / 0.20 everywhere else

export const GOLD = { power: 2.1, colour: [1, 0.68, 0.34] };

export function doorMoment(A, c, f, narrow = false) {
  const inDay = c.room < 0.86, d = inDay ? A.day(c.sun) : A.LIGHT.street;
  const m = A.moment({ t: c.sun, night: c.room, lamp: c.lamp, street: c.street, car: c.car, shutter: c.shutter, slats: 1, fit: f });
  m.page = c.page;
  m.level = A.beforeCurve(c.page).map((v, i) => v / A.LIGHT.paint[i]);
  if (inDay) {
    // while the room turns blue the sun turns to gold and stays as bright as it was, until the shutter cuts it off. With its power and colour of four o'clock the patch on the counter
    // sank with the room and got the colour of raw wood
    const gold = Math.min(1, c.room / 0.45);
    m.sun.power = d.power * c.keep * mix(1, GOLD.power, gold);
    m.sun.colour = m.sun.colour.map((v, i) => mix(v, GOLD.colour[i], gold));
  }
  if (c.beam) m.car.power *= c.beam;
  // at[0] holds the place of the window along its wall; the light through the middle of its sill now meets the counter at WINDOW_Z
  const away = A.moment({ t: c.sun, night: c.room, fit: { ...f, keep: [] } }).sun.at[0] - d.z;
  m.sun.at = [mix(m.sun.at[0], away + (narrow ? WINDOW_Z.narrow : WINDOW_Z.wide), c.view), m.sun.at[1]];
  return m;
}

// The telephone's light on the counter: a lit rectangle seen from a level surface has an exact formula (Lambert), one line per edge. Everything of the screen is above the counter, so nothing has to be cut.
// uScreen: the four corners of the screen in page places as one sees them from the lit side: lower left, lower right, upper right, upper left (what lies behind the screen gets nothing).
// uScreenLight: mean colour of the screen's picture, linear. Add the result to uLevel in the counter's shader. Checked against Blender.
// (In the page it is SCREEN in src/three/glsl.js, for any surface; this one is the sum in short.)
export const PHONE_GLSL = /* glsl */ `
uniform vec3 uScreen[4]; uniform vec3 uScreenLight;
vec3 phoneOn(vec3 p) {
  float s = 0.0; for (int i = 0; i < 4; i++) { vec3 a = normalize(uScreen[i] - p), b = normalize(uScreen[(i + 1) & 3] - p), n = cross(a, b); s += acos(clamp(dot(a, b), -1.0, 1.0)) * n.y / max(length(n), 1e-6); }
  return uScreenLight * max(0.0, -s * 0.1591549);
}`;
export function phoneOn(p, screen, light) { // the same in plain numbers, for checks
  const sub = (a, b) => a.map((v, i) => v - b[i]), len = (a) => Math.hypot(...a), unit = (a) => { const l = len(a); return a.map((v) => v / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  let s = 0; for (let i = 0; i < 4; i++) { const a = unit(sub(screen[i], p)), b = unit(sub(screen[(i + 1) % 4], p)), n = cross(a, b); s += (Math.acos(Math.min(1, Math.max(-1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))) * n[1]) / Math.max(len(n), 1e-6); } return light.map((v) => (v * Math.max(0, -s)) / (2 * Math.PI));
}
