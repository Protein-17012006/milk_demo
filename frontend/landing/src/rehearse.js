// The first time a browser's graphics process draws a new kind of thing (a gradient inside round corners, a dashed line, a number that fades in, a new material), it stops for 0.1 to 0.2 seconds to
// prepare it. On a first visit that would fall into the opening and the first reading. So everything is drawn once before it is needed, where nobody sees it.

// Words and marks: a row in each of its four states, outlines, tags, the thin line; at one hundredth of its strength, while the shelf is still being prepared. Returns how to end it.
export function rehearse() {
  const box = document.createElement("div"),
    row = document.querySelector(".rows li");
  /* its copies must not be taken for the list itself */ if (!row) return () => {};
  box.className = "rehearsal";
  box.setAttribute("aria-hidden", "true");
  box.inert = true;
  const list = document.createElement("ul");
  list.className = "rows";
  for (const [state, n, fill] of [
    ["in", 4, 100],
    ["low", 2, 32],
    ["low", 1, 61],
    ["out", 0, 0],
    ["hidden", "–", 0],
  ]) {
    const li = row.cloneNode(true);
    li.removeAttribute("data-row");
    li.dataset.state = state;
    li.querySelector(".n").innerHTML = `<span><i>${n}</i></span>`;
    li.querySelector(".level").style.backgroundSize = `100% ${fill}%`;
    li.querySelector(".says").classList.add("open");
    list.append(li);
  }
  box.append(list);
  box.insertAdjacentHTML(
    "beforeend",
    `<svg class="marks" width="300" height="80">${["seen", "none", "unseen"].map((k, i) => `<g class="mark ${k}" transform="translate(${10 + 90 * i} 8)"><path class="hair" stroke-linecap="${i > 1 ? "butt" : "square"}" d="M0 0h50v60h-50z"/><path class="line" stroke-linecap="${i > 1 ? "butt" : "square"}" d="M0 0h50v60h-50z"/></g><g class="tag ${k}" transform="translate(${64 + 90 * i} 30)"><rect class="halo" x="-.5" y="-.5" width="25" height="25" rx="2.5"/><rect width="24" height="24" rx="2"/><text x="12" y="17.7" text-anchor="middle">${i}</text></g>`).join("")}<line x1="0" y1="74" x2="290" y2="60" stroke="var(--mark)" stroke-width="1.5"/></svg><i class="led" style="opacity:.6"></i>`,
  );
  document.body.append(box);
  const moves = [...box.querySelectorAll(".n, .state, .tag, .mark")].map((e) => e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, iterations: Infinity }));
  for (const e of box.querySelectorAll(".level"))
    moves.push(e.animate([{ backgroundSize: "100% 100%" }, { backgroundSize: "100% 0%" }], { duration: 300, iterations: Infinity })); // the level that sinks is the most expensive of them: 0.2 s the first time
  return () => {
    moves.forEach((m) => m.cancel());
    box.remove();
  };
}

// Between two pieces of work that have to be done now: the browser gets a turn, so a press, a key or a picture that is due does not wait for all of them.
export const turn = () =>
  window.scheduler?.yield
    ? scheduler.yield()
    : new Promise((ok) => {
        const { port1, port2 } = new MessageChannel();
        port1.onmessage = () => {
          port1.close();
          ok();
        };
        port2.postMessage(0);
      });

// ... and somebody is scrolling: then a turn is not enough, the browser goes on with our next piece first. This waits until a picture has really been shown (in a hidden window there is none: not longer than that)
export const shown = () =>
  new Promise((ok) => {
    const late = setTimeout(ok, 50);
    requestAnimationFrame(() => {
      clearTimeout(late);
      setTimeout(ok, 0);
    });
  });

// Work for a quiet moment, one piece after the other: only while nothing moves, nobody reads and the pointer rests, so that no pause can be felt.
export class Quiet {
  constructor(calm) {
    this.calm = calm;
    this.jobs = [];
    this.touched = 0;
    for (const n of ["pointermove", "pointerdown", "keydown", "wheel", "touchstart", "scroll"])
      addEventListener(
        n,
        () => {
          this.touched = performance.now();
        },
        { passive: true },
      );
  }
  get now() {
    return !document.hidden && performance.now() - this.touched >= 250 && this.calm();
  }
  add(...jobs) {
    this.jobs.push(...jobs);
    this.run();
  }
  first(...jobs) {
    this.jobs.splice(this.on ? 1 : 0, 0, ...jobs);
    this.run();
  } // right after the one that is running
  run() {
    if (!this.on && this.jobs.length) {
      this.on = true;
      this.next();
    }
  }
  // a job that answers true wants another turn
  next() {
    idle(async () => {
      if (!this.jobs.length) {
        this.on = false;
        return;
      }
      if (!this.now) {
        setTimeout(() => this.next(), 160);
        return;
      }
      const more = await this.jobs[0]();
      if (!more) this.jobs.shift();
      this.next();
    });
  }
  // one turn for somebody who works in small pieces: the next quiet moment; at once if urgent() says so
  turn(urgent = () => false) {
    return new Promise((ok) => {
      const look = () => {
        if (urgent()) setTimeout(ok, 0);
        else if (this.now) idle(ok);
        else setTimeout(look, 120);
      };
      look();
    });
  }
}
const idle = window.requestIdleCallback ? (f) => requestIdleCallback(() => f(), { timeout: 900 }) : (f) => setTimeout(f, 80);
