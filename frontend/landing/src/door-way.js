// The way to the real log in page, as far as it is words: the button that was pressed becomes the button of the form, the boxes open above it, what stood here before fades. Nothing here takes a letter:
// it is a drawing of the form in the place where the real one stands a moment later (the same words and measures as components/auth). When what happens: DOOR in evening/evening.js.
import { DOOR, ease } from "./evening/evening.js";

const $ = (q, e = document) => e.querySelector(q),
  $$ = (q, e = document) => [...e.querySelectorAll(q)];
const FAST = CSS.supports("transition-timing-function", "linear(0, 1)") ? `linear(${Array.from({ length: 25 }, (_, i) => ease(i / 24).toFixed(4)).join()})` : "cubic-bezier(0.16, 0.84, 0.44, 1)"; // "ease" of evening.js, for the browser
// blocks of the page that fade when the door opens
const OLD = [".intro h1", ".intro .lead", ".hint", ".reading", ".strip", ".tools", ".changed > *", ".how .step", ".people .step", ".last h2", ".way-in"];

const field = (name, more = "") => `<div class="field"><p class="label">${name}</p><div class="box">${more}</div></div>`,
  FIELDS = field("Email") + field("Password", '<i class="show">Show</i>'),
  RULES = ["At least 8 characters", "Upper and lower case letters", "A number", "A symbol"], // lib/auth-ui.ts has them for the real form
  ends = (act, ask, other) => `<div class="acts"><i class="button">${act}</i><p class="foot">${ask} <i class="link">${other}</i></p></div>`,
  FORMS = {
    login: `<h1>Log in</h1><div class="form">${FIELDS}<div class="under"><i class="link">Forgot your password?</i></div>${ends("Log in", "No account yet?", "Sign up")}</div>`,
    register: `<h1>Create an account</h1><p class="say">An administrator approves each new account.</p><div class="form">${FIELDS}<ul class="rules">${RULES.map((r) => `<li><i class="fill"></i>${r}</li>`).join("")}</ul><div class="under"></div>${ends("Sign up", "Already have an account?", "Log in")}</div>`,
  };

let moving = [];
const move = (e, frames, [a, b], easing = "linear", fill = "backwards") => {
  if (!e) return;
  const m = e.animate(frames, { delay: a * 1000, duration: (b - a) * 1000, easing, fill });
  moving.push(m);
  return m;
};

export function enter(step, { link, box }, gone) {
  stop();
  const door = $(".door .step"),
    seen = [{ opacity: 0 }, { opacity: 1 }],
    named = gone.named; // the page's name stood in the picture already (the closing): it stays, it does not fade in
  door.innerHTML = FORMS[step];
  document.body.append(gone.words);
  moving.push(gone.words);
  move(gone.words, [{ opacity: 1 }, { opacity: 0 }], DOOR.out, "linear", "both").onfinish = () => gone.words.remove();
  if (link.matches(".closing *") && !named) move($(".brand"), seen, DOOR.title);
  move($("h1", door), seen, DOOR.title);
  move($(".say", door), seen, DOOR.title);
  $$(".field", door).forEach((f, i) => {
    const at = DOOR.fields[i];
    move($(".box", f), [{ clipPath: "inset(-6px calc(100% + 8px) -6px -6px)" }, { clipPath: "inset(-6px -6px -6px -6px)" }], at, FAST);
    move($(".label", f), seen, [at[0], at[0] + (at[1] - at[0]) * 0.62]);
    move($(".show", f), seen, [at[1], at[1] + 0.04]);
  });
  for (const e of $$(".under, .foot, .rules", door)) move(e, seen, DOOR.rest);
  const button = $(".button", door);
  if (!link.matches(".button, .big")) return void move(button, seen, DOOR.fields[0]);
  // a plain orange box on a straight way: its corners get rounder as it becomes a button, its word scales with it
  const r = button.getBoundingClientRect(),
    s = getComputedStyle(gone.pressed),
    t = getComputedStyle(button),
    word = link.matches(".big") ? s : t,
    c = document.createElement("i");
  c.className = "carry";
  c.setAttribute("aria-hidden", "true");
  c.textContent = button.textContent;
  document.body.append(c);
  moving.push(c);
  const at = (b, f, round) => ({ left: b.x + "px", top: b.y + "px", width: (b.w ?? b.width) + "px", height: (b.h ?? b.height) + "px", borderRadius: round, fontSize: f.fontSize, fontStretch: f.fontStretch, letterSpacing: f.letterSpacing });
  move(button, [{ opacity: 0 }, { opacity: 0 }], DOOR.button);
  move(c, [at(box, word, word === s ? "0px" : t.borderRadius), at(r, t, t.borderRadius)], DOOR.button, FAST, "both").onfinish = () => c.remove();
}

export function stop() {
  const all = moving;
  moving = [];
  for (const m of all) m.cancel ? m.cancel() : m.remove();
  $(".door .step").innerHTML = "";
}

// Pictures of the old words, exactly where they stand: they fade over the form while their originals are gone already
export function ghosts(pressed) {
  const all = document.createElement("div");
  all.className = "ghosts";
  all.inert = true;
  all.setAttribute("aria-hidden", "true");
  for (const e of OLD.flatMap((q) => $$(q))) {
    const r = e.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight || r.width < 2 || e.contains(pressed) || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    let c = e.cloneNode(true);
    for (const i of [c, ...$$("[id]", c)]) i.removeAttribute("id");
    const drawn = $$("canvas", e);
    $$("canvas", c).forEach((k, i) => drawn[i].width && k.getContext("2d").drawImage(drawn[i], 0, 0)); // a copy of a canvas is empty
    c.style.cssText += `; position: fixed; left: ${r.x}px; top: ${r.y}px; width: ${r.width + 1}px; margin: 0; translate: none; transform: none; z-index: auto`;
    // the style of a block hangs on what it stands in: the same names around it, without boxes of their own
    for (let p = e.parentElement; p && p.localName !== "main"; p = p.parentElement) {
      const w = document.createElement(p.localName === "header" ? "div" : p.localName);
      w.className = p.className;
      w.style.setProperty("display", "contents", "important");
      w.append(c);
      c = w;
    }
    all.append(c);
  }
  return { words: all, pressed, named: !!$(".big.on ~ .brand")?.checkVisibility({ visibilityProperty: true }) };
}
