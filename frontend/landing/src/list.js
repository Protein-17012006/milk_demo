// The list beside the shelf. It only ever says what the last reading found.
import { stateOf, STATES } from "./model.js";

const ROLL = { duration: 320, easing: "cubic-bezier(.2,.75,.25,1)", fill: "both" };
export const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// Digits stand in cells of the same width (the font's own tabular digits have a slashed zero, which looks like code).
export const cells = (text) =>
  [...text].map((d) => {
    const s = document.createElement("i");
    s.textContent = d;
    return s;
  });

// A number that rolls to its new value: down when it falls, up when it grows, never when it stays.
export function roll(el, value) {
  const now = el.firstElementChild,
    text = value === null ? "–" : String(value);
  if (now?.dataset.v === text) return false;
  const next = document.createElement("span");
  next.dataset.v = text;
  next.append(...cells(text));
  const old = Number(now?.dataset.v),
    up = !(value < old);
  for (const e of [...el.children]) if (e !== now) e.remove();
  el.append(next);
  if (!now) return true;
  if (reduced()) {
    now.remove();
    next.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160 });
    return true;
  }
  now.getAnimations().forEach((a) => a.finish());
  now.animate(
    [
      { transform: "translateY(0)", opacity: 1 },
      { transform: `translateY(${up ? -90 : 90}%)`, opacity: 0 },
    ],
    ROLL,
  ).onfinish = () => now.remove();
  next.animate(
    [
      { transform: `translateY(${up ? 90 : -90}%)`, opacity: 0 },
      { transform: "translateY(0)", opacity: 1 },
    ],
    ROLL,
  );
  return true;
}

export class List {
  // rows: the list with the names; cells: the numbers right under the shelf (phones), one under each lane
  constructor(rows, cells) {
    const small = [...cells.children];
    this.rows = [...rows.querySelectorAll("[data-row]")].map((el, k) => ({
      els: [el, small[k]],
      ns: [el.querySelector(".n"), small[k].querySelector(".n")],
      word: el.querySelector(".word"),
      says: el.querySelector(".says"),
      v: undefined,
    }));
    if (!document.documentElement.classList.contains("again")) this.clear(); // back from another page: the printed numbers stay until the live ones take their place
  }
  // Nothing has been read yet.
  clear() {
    for (const r of this.rows) {
      r.v = undefined;
      r.ns.forEach((n) => n.replaceChildren());
      r.els.forEach((el) => {
        el.dataset.state = "none";
      });
      r.says.classList.remove("open");
    }
  }
  // Which row may open its second line: only one whose product is not in view, where the line says something new ("we do not guess"). What ran out and what is low is said by the number, the level and the word already:
  // a line more for each of them was one voice too many just when somebody has understood the game. And only as long as the closing sentence stays inside the window (on a phone the page simply gets longer).
  choose(values, changed) {
    this.end ??= document.querySelector(".drawing");
    const want = changed.filter((k) => values[k] === null);
    if (matchMedia("(max-width: 760px)").matches) return want;
    let left = innerHeight - 8 - (this.end.getBoundingClientRect().bottom + scrollY) + this.rows.reduce((s, r) => s + r.says.offsetHeight, 0);
    return want.filter((k) => {
      const line = this.rows[k].says.firstElementChild,
        was = line.textContent;
      line.textContent = STATES[stateOf(values[k])].says;
      const need = line.scrollHeight + 3;
      line.textContent = was;
      if (need > left) return false;
      left -= need;
      return true;
    });
  }
  shut(k) {
    this.rows[k].says.style.display = "none";
  }
  // Somebody touches the shelf: the second lines belong to what was there before.
  close() {
    for (const r of this.rows) r.says.classList.remove("open");
  }
  // The end of a reading: every number, word and second line as it stands now, without any movement of its own.
  put(values, open) {
    values.forEach((v, k) => {
      const r = this.rows[k],
        s = stateOf(v);
      r.v = v;
      for (const n of r.ns) {
        const e = document.createElement("span");
        e.dataset.v = v === null ? "–" : String(v);
        e.append(...cells(e.dataset.v));
        n.replaceChildren(e);
        n.style.opacity = "";
      }
      r.word.textContent = STATES[s].word;
      for (const el of r.els) {
        el.dataset.state = s;
        delete el.dataset.now;
        const l = el.querySelector(".level");
        if (l) l.style.backgroundSize = "";
      }
      const line = r.says.firstElementChild;
      r.says.style.cssText = line.style.cssText = "";
      line.textContent = STATES[s].says;
      r.says.classList.toggle("open", open.includes(k));
    });
  }
  // Phones: the number under the shelf has just changed, and the row of the same product changes with it.
  turn(k, value, open) {
    const r = this.rows[k],
      s = stateOf(value);
    if (r.v === value) return;
    r.v = value;
    roll(r.ns[0], value);
    r.word.textContent = STATES[s].word;
    r.els[0].dataset.state = s;
    r.says.firstElementChild.textContent = STATES[s].says;
    r.says.classList.toggle("open", open);
  }
  // One number of the first reading.
  write(k, value) {
    const r = this.rows[k],
      s = stateOf(value);
    if (r.v === value) return;
    r.v = value;
    r.ns.forEach((n) => roll(n, value));
    r.word.textContent = STATES[s].word;
    for (const el of r.els) el.dataset.state = s;
    if (!reduced()) for (const e of [...r.ns, r.word.parentNode]) e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160 });
  }
}
