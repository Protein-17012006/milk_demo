// "What changed". The number that is new runs into a slot in the page, and out of the slot comes a photo on paper. The next photo pushes it away: it flies up to the wall over the shelf and hangs there, the older
// ones move on, more than four wait in a pile ("3 more"). On a phone the older ones hang on a rail that one swipes. Point at a photo: its product answers on the shelf. Press it: the shelf goes back to that moment, until
// somebody presses "Back to now", an empty place, the shelf itself or Esc, or scrolls away.
// How a sheet looks and moves at any moment is sums (paper/paper.js); here is which sheet is where, and when. No loop of its own: reading.js asks step(now) in every picture, whoever has the say, so a sheet that is half
// out comes out. places/shelf.js fetches this file in a quiet moment or at the first touch: it is not part of the first screen.
import { Marks, lookAt, markPhoto } from "./marks.js";
import { PRODUCTS } from "./products.js";
import { stateOf, STATES } from "./model.js";
import { saying, short, since, ago, theShelf, weight } from "./words.js";
import { cells } from "./list.js";
import { clamp, smooth, mix } from "./motion.js";
import * as G from "./paper/paper.js";
import * as D from "./scan/signs.js";

const $ = (q) => document.querySelector(q),
  { SHEET, WALL } = G,
  LONG_AGO = -1e9, // a movement that began then is over
  MOST = 8, // photos kept: one under the slot, four on the wall, three in the pile
  GAP = 10, // between two older photos on the phone
  CAP = 54; // the room under a photo on the wall: its name, and what has happened
const PIECES = `<button type="button"><span class="sheet"><i class="shade"></i><span class="paper"><i class="bend"></i><i class="bend curl"></i><canvas class="print"></canvas><i class="grain"></i><i class="gloss"></i><i class="gloss curl"></i></span><i class="frame"></i></span><span class="words"></span><span class="brief" aria-hidden="true"><b></b><span></span></span></button>`;
const pause = (ms) => new Promise((ok) => setTimeout(ok, ms));
// "Slide Cheese ran out", every line of it into an element; between: what stands between two of them
const tellInto = (e, lines, between) =>
  lines.forEach(([name, says], i) => {
    const b = document.createElement("strong");
    b.textContent = name;
    e.append(...(i ? [between()] : []), b, " " + says);
  });

export class Changes {
  constructor(page, shelf) {
    this.page = page;
    this.shelf = shelf;
    for (const k of ["stage", "shop", "reader", "theme"]) this[k] = page[k];
    this.log = $(".log");
    for (const k of ["slot", "photos", "ask", "rail", "more", "said"]) this[k] = this.log.querySelector("." + k);
    this.then = $(".changed .then");
    this.canvas = page.holder.querySelector("canvas");
    this.numbers = [...document.querySelectorAll(".cells .cell")];
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    page.svg.append(g);
    this.marks = new Marks(g);
    this.grain = `url(${G.grain().toDataURL()})`;
    this.falls = [...falls(BEND), ...falls(GLOSS)].map((c) => `url(${c.toDataURL()})`);
    this.trail = softTrail();
    this.seed = 2;
    this.grace = 0;
    this.was = 0;
    this.reset();
    this.stage.over.push(() => this.grab());
    this.more.addEventListener("click", () => this.unfold(true));
    this.then.querySelector("button").addEventListener("click", () => this.back({ focus: true }));
    // One listener for Esc, and one press does one thing: what the hand carries goes home (hand/hand.js sees to that itself), then back to now, then the pile folds. In the form it does nothing
    addEventListener(
      "keydown",
      (e) => {
        const { hand } = this.shop,
          at = document.activeElement;
        if (e.key !== "Escape" || page.route.step || hand.held || hand.box.held || hand.down) return;
        if (this.past) this.back({ focus: this.past.li.contains(at) || this.then.contains(at) });
        else this.unfold(false);
      },
      true,
    );
    // a press on the picture: while it shows an earlier moment, back to now; on an empty place the pile folds
    this.canvas.addEventListener("click", (e) => {
      const r = this.canvas.getBoundingClientRect();
      if (this.past) this.back();
      else if (this.open && !this.shop.hand.find(e.clientX - r.x, e.clientY - r.y)) this.unfold(false);
    });
    setInterval(() => this.age(), 5000);
    // On a phone the list and this section stand above what one looks at further down. When they grow or shrink out of sight (a second line, "Put everything back", a photo with two lines of words), the page must not
    // move under the eye (css: overflow-anchor)
    for (const e of [$(".hero"), shelf.section]) {
      let tall = e.offsetHeight;
      new ResizeObserver(() => {
        if (!e.offsetHeight) return; // the door is open and the section is not in the page: it comes back as high as it was, and that is no growing (Back from the form would land 1,150 px further down)
        const more = e.offsetHeight - tall;
        tall += more;
        if (more && this.narrow && !page.route.step && e.getBoundingClientRect().bottom - more <= this.under) scrollBy({ top: more, behavior: "instant" });
      }).observe(e);
    }
    this.fit();
  }
  get narrow() {
    return this.shop.layout.narrow;
  }
  get calm() {
    return this.shop.calm;
  }
  // on a phone the shelf covers the upper part of the window: from here on one sees the page. (In a very low window the shelf goes away with the page: css/phone.css)
  get under() {
    return this.narrow ? Math.max(0, this.page.holder.getBoundingClientRect().bottom) : 0;
  }
  // the light step of quality: the paper neither bends nor swings
  get stiff() {
    return this.page.quality.name === "light";
  }
  reset() {
    this.sheets = []; // the newest first. state: "waits" (only its edge looks out of the slot), "out" (under the slot), "hung"
    this.wanted = this.shot = null; // the photo that is to be taken, the one that has been taken
    this.past = this.present = this.turn = this.asked = this.about = null; // which photo the shelf shows, how it really stands, the light on its way back; what the shelf answers, whose words stand on the wall
    this.changed = this.open = this.gone = false; // has the visitor changed anything; is the pile spread out; has the shelf lost the say
    this.spread = 0;
    this.dy = -400;
  }

  // ---- sizes: the sheet under the slot, the free stretch of wall over the goods, or the rail of the phone
  fit() {
    const { log, stage, narrow } = this,
      W = this.slot.offsetWidth - 16;
    if (W < 40) return; // not in the page at this moment (the form is there): fit() comes again
    this.finish();
    const e = SHEET.edge * (W < 380 ? 0.85 : 1);
    this.W = W;
    this.rim = e;
    this.H = (W - 2 * e) / SHEET.ratio + 2 * e + 2;
    this.old = Math.round(innerWidth * (innerWidth < 600 ? 0.308 : 0.207)); // how wide an older photo is on the phone
    for (const [n, v] of [["--high", this.H.toFixed(2) + "px"], ["--rim", e + "px"], ["--old", this.old + "px"], ["--k", (this.old / W).toFixed(4)]]) log.style.setProperty(n, v);
    this.bare = false;
    this.rail.style.left = "";
    if (!narrow) {
      const L = this.shop.layout,
        see = D.projector(this.shelf.views.shelf, stage.h),
        roof = Math.min(...L.zones.map((z) => see(z.x, L.size[z.kind].h, -L.deep)[1])), // the highest lid
        left = log.getBoundingClientRect().left + log.offsetWidth + 60,
        whole = (WALL.first * (1 - WALL.shrink ** WALL.show)) / (1 - WALL.shrink) + WALL.gap * (WALL.show - 1) + WALL.free,
        k = Math.min(1.25, (innerWidth - 44 - left) / whole, ((roof - WALL.top - CAP) * W) / this.H / WALL.first); // photo and words end above the goods
      this.wall = { left, right: left + whole * k, high: WALL.top + (WALL.first * k * this.H) / W + CAP };
      this.bare = k < 0.42; // a window as low as a phone on its side has no room for older photos
      this.rail.style.left = left - 16 + "px";
    }
    for (const s of this.sheets) s.key = s.bow = s.capAt = "";
    this.words();
    this.stage.wake();
  }
  // how much room the words of the newest photo need: below them stands the invitation, or the rail of the phone
  words() {
    const s = this.sheets.find((o) => o.state === "out");
    this.log.style.setProperty("--words", (s?.words.offsetHeight || 48) + "px");
  }
  // whatever moves is at its end at once
  finish() {
    for (const s of this.sheets) {
      if (s.state === "out") s.t0 = LONG_AGO;
      s.off = LONG_AGO;
      s.n += s.moves.length;
      s.moves = [];
    }
    this.spread = this.open ? 1 : 0;
  }
  // another size of the window: back to now without a flight, everything at its end, every place measured anew
  resized() {
    this.forget(); // the reading begins again
    this.back({ atOnce: true });
    this.fit();
  }
  // the shelf is arranged anew: another shelf, nothing has changed on it yet
  clear() {
    if (this.past) this.leaveThen();
    for (const s of this.sheets) this.drop(s);
    this.marks.clear();
    this.reset();
    this.log.classList.remove("out", "own", "hangs");
    this.fit();
  }

  // ---- a photo: taken from the picture that has just been drawn, round what is new. before: the reading before this one; atOnce: the shelf is being left, there is no next picture of it
  shoot(result, before, news, atOnce = false) {
    this.wanted = { result, before, news, shown: atOnce };
    const { stage, shop } = this;
    if (stage.lost) this.wanted = null;
    if (!atOnce) stage.draw = true;
    else if (this.wanted) {
      const { view, fade } = stage;
      stage.fade = null; // not the picture that is just leaving
      shop.settled(() => {
        stage.look(this.shelf.views.shelf);
        stage.render();
      });
      stage.fade = fade;
      if (view) stage.look(view);
      stage.draw = true;
    }
  }
  grab() {
    const q = this.wanted;
    if (!q) return;
    this.wanted = null;
    const { stage, shop, narrow } = this,
      { result, before } = q,
      L = shop.layout,
      t = shop.tickets,
      see = shop.eye,
      news = [...q.news].sort((a, b) => weight(result[b]) - weight(result[a])),
      covered = news.some((k) => result[k] === null),
      high = covered || news.some((k) => L.zones[k].kind === "can"),
      base = (stage.view.s / (narrow ? 60 : 85.3)) * (narrow ? (high ? 306 : 270) : covered ? 620 : high ? 560 : 470), // closer round low goods
      mid = news.map((k) => t[k][0] + t[k][2] / 2),
      [a, b] = [Math.min(...mid), Math.max(...mid)],
      r = stage.canvas.width / stage.w, // everything below lies on whole pixels of the picture: the photo is a plain copy, as sharp as the picture itself
      even = (n) => Math.round(n * r) / r,
      w = even(Math.min(stage.w, stage.h * SHEET.ratio, Math.max(base, b - a + base * 0.62))),
      h = even(w / SHEET.ratio),
      low = Math.max(...news.map((k) => t[k][1] + t[k][3] / 2)),
      end = narrow ? 0 : see(-L.board.w / 2, 0, L.board.z + L.board.d / 2)[0] - 32,
      x = even(clamp((a + b - w) / 2, Math.min(end, stage.w - w), stage.w - w)),
      y = even(clamp(low - h * (covered ? 0.9 : 0.857), 0, stage.h - h)),
      img = document.createElement("canvas"),
      c = img.getContext("2d"),
      move = (f) => f && { ...f, x: f.x - x, y: f.y - y }; // counted from the corner of the photo
    img.width = Math.min(1240, Math.round(w * r));
    img.height = Math.round((img.width * h) / w);
    c.fillStyle = this.theme.page; // the picture is transparent where the counter is plain
    c.fillRect(0, 0, img.width, img.height);
    if (img.width === Math.round(w * r)) c.imageSmoothingEnabled = false;
    else c.imageSmoothingQuality = "high";
    c.drawImage(stage.canvas, x * r, y * r, w * r, h * r, 0, 0, img.width, img.height);
    this.shot = {
      img,
      w,
      h,
      news,
      result,
      marks: {
        at: lookAt(shop, result).map((p) => ({ ...p, units: p.units.map((u) => ({ box: move(u.box) })), block: move(p.block), spot: move(p.spot) })),
        face: move(D.faceOfBlock(...shop.cardboard)),
      },
      lines: news.map((k) => [PRODUCTS[k].name, saying(before[k], result[k])]),
      brief: short(before[news[0]], result[news[0]]).replace(/^:? /, "") + (news.length > 1 ? `, and ${news.length - 1} more` : ""), // under a photo on the wall: "ran out", "2 left"
      at: q.at ?? Date.now(),
      hour: this.page.director.now?.light.t ?? 0.15,
      snap: this.rest(),
      first: !!q.first,
      shown: q.shown,
    };
    if (q.first) this.land();
  }
  // the shelf as it stands once everything on its way has arrived
  rest() {
    const { hand } = this.shop,
      s = hand.snapshot();
    for (const { u, go } of hand.queue) s.lanes[hand.lanes.indexOf(u.lane)] += go === "back" ? 1 : -1;
    return s;
  }
  // The number is where it belongs: the photo may come out as soon as somebody can see it
  land() {
    const q = this.shot,
      [last] = this.sheets;
    this.shot = null;
    if (!q) return;
    if (!q.first) this.changed = true;
    if (last?.q.first && last.state === "waits") this.drop(last);
    this.sheets.unshift(this.sheet(q));
    for (const f of this.page.onPhoto) f();
    for (const s of this.sheets.slice(MOST)) this.drop(s);
    if (q.shown) this.feed(LONG_AGO);
    this.stage.wake();
  }
  // Who only scrolls sees a photo come out, too: the one of the first reading. As soon as the visitor has changed something it is not needed any more. shown: it hangs there already (the page was opened here)
  first(shown = false) {
    const { last, due, busy } = this.reader,
      { director } = this.page;
    if (this.sheets.length || this.changed || this.wanted || this.shot || !last || busy || due < Infinity || !this.shop.still || this.shop.opening) return;
    if (director.lead !== this.shelf || director.moving) return;
    const news = last.map((n, k) => k).filter((k) => weight(last[k]));
    if (!news.length) return;
    this.wanted = { result: last, before: last.map(() => Infinity), news, at: this.shelf.readAt, first: true, shown };
    this.stage.draw = true;
    this.stage.wake();
  }
  // for the drawn telephones (How it works, the closing): the newest entry as film/phone-page.js wants it ("changed"), and when it was. null: nothing yet
  get newest() {
    const q = this.sheets[0]?.q;
    if (!q) return null;
    const own = q.marks.at.filter((p) => q.news.includes(p.k)),
      units = (l) => l.flatMap((p) => p.units.map((u) => u.box)),
      mine = units(own).map((box) => ({ box, reach: 1, out: 0 })),
      none = own.filter((p) => p.kind === "none").map((p) => D.outline(D.grow(p.block, D.MARK.pad), [], 0.5));
    return {
      text: q.lines[0].join(" "),
      photo: q.img,
      marks: {
        box: [0, 0, q.w, q.h],
        lines: mine.length ? D.outlines(mine, { marked: mine, bodies: units(q.marks.at.filter((p) => !own.includes(p))), solid: [q.marks.face] }) : null,
        none: none.join("") || null,
      },
      at: q.at,
    };
  }

  // ---- a sheet in the page: a button in a list, the newest first
  sheet(q, into = this.photos) {
    const li = document.createElement("li");
    li.innerHTML = PIECES;
    const at = (c) => li.querySelector("." + c),
      seed = ++this.seed,
      s = { q, li, button: li.firstElementChild, el: at("sheet"), paper: at("paper"), cv: at("print"), words: at("words"), seed, own: G.uneven(seed) };
    // where: state, begin of its print, of its flight, its place on the wall, moves still to be made; how far it leans forward and how fast; what is painted, how the paper is cut
    Object.assign(s, { state: "waits", t0: Infinity, off: LONG_AGO, n: 0, moves: [], up: 0, speed: 0, lifted: false, key: "", bow: "" });
    at("grain").style.backgroundImage = this.grain;
    li.querySelectorAll(".bend, .gloss").forEach((e, i) => (e.style.backgroundImage = this.falls[i]));
    tellInto(s.words, q.lines, () => document.createElement("br"));
    s.time = s.words.appendChild(document.createElement("time"));
    s.cap = at("brief");
    s.cap.firstElementChild.textContent = q.lines[0][0];
    s.cap.lastElementChild.textContent = q.brief ?? "";
    this.tell(s);
    const lift = (on) => (e) => {
      if (e.pointerType === "touch" || (e.type === "focus" && !s.button.matches(":focus-visible"))) return;
      s.lifted = on && !this.inPile(s);
      this.stage.wake();
    };
    for (const [n, on] of [["pointerenter", true], ["pointerleave", false], ["focus", true], ["blur", false]]) s.button.addEventListener(n, lift(on));
    s.button.addEventListener("focus", () => this.come(s));
    s.button.addEventListener("click", () => (this.inPile(s) ? this.unfold(true) : this.go(s)));
    into.prepend(li);
    return s;
  }
  drop(s) {
    if (this.past === s) this.back({ atOnce: true });
    s.li.remove();
    s.cv.width = s.q.img.width = 0; // the memory is given back at once
    this.sheets = this.sheets.filter((o) => o !== s);
  }
  tell(s) {
    const ms = Date.now() - s.q.at;
    s.time.textContent = since(ms);
    s.button.setAttribute("aria-label", `${s.q.lines.map((l) => l.join(" ")).join(", ")}, ${ago(ms)}. Show the shelf at that moment.`);
  }
  age() {
    for (const s of this.sheets) this.tell(s);
    if (this.past) this.then.firstElementChild.textContent = theShelf(Date.now() - this.past.q.at);
    if (this.about) this.caption(this.about);
  }
  // the keyboard has come to a photo that is out of sight: the page goes there (and then the photo comes out)
  come(s) {
    const r = this.slot.getBoundingClientRect();
    if (s.button.matches(":focus-visible") && r.width && !this.sees(r)) this.show();
  }
  // where the section stands well: slot, paper and shelf together (on a low phone the slot moves close to the shelf, so that the words under the paper are in the window, too)
  show() {
    const { holder } = this.page,
      high = getComputedStyle(holder).position === "sticky" ? holder.offsetHeight : 0,
      gap = clamp(innerHeight - high - this.H - 78, 3, 22),
      y = this.narrow ? this.slot.getBoundingClientRect().y + scrollY - high - gap : this.shelf.y(this.shelf.section);
    scrollTo({ top: y, behavior: this.calm ? "instant" : "smooth" });
  }

  // ---- out of the slot, up to the wall
  // is the whole place of the paper in sight? part: so much of it is enough
  sees(r, part = 1) {
    const top = this.narrow ? this.under - 8 : -this.H * (1 - part); // (on a computer the paper goes out at the top edge of the window, with the page: nothing covers it there)
    return r.y > top && r.y < Math.max(top + 40, innerHeight - 20 - this.H * part);
  }
  // May a photo come out now? When its whole place is in sight and the scrolling is slow; or when somebody has stopped where only most of it is: he would wait in vain (in a window 640 high the whole place is in sight for 50 px of scrolling)
  ready(r, now) {
    const { director } = this.page;
    if (director.goal !== this.shelf || director.lead !== this.shelf || !(this.sees(r, 0.55) || this.above(r)) || director.pace >= innerHeight) return false; // (lead: whoever comes back from below is still on the way: first the shelf arrives, then the photo comes)
    // (no pace is not yet standing: when the browser pauses while somebody flies past, the director knows no pace for a moment, and the photo came out for nobody)
    const stood = now - director.movedAt,
      enough = this.sees(r) ? 70 : 450;
    if (stood > enough || (enough < 450 && director.pace)) return true;
    clearTimeout(this.waker);
    this.waker = setTimeout(() => this.stage.wake(), enough + 10 - stood);
    return false;
  }
  // Computer: most of the paper has gone out at the top, but its words and the shelf are still there, and one can still take something. Whoever does finds the new photo hanging, nobody performs above the window
  above(r) {
    return !this.narrow && r.y <= -this.H * 0.45 && r.y > -this.H - 90;
  }
  // The newest photo comes out; the one that hung there flies to the wall; others that waited hang there already
  feed(now) {
    const waits = this.sheets.filter((s) => s.state === "waits"),
      next = waits.shift(),
      home = this.sheets.find((s) => s.state === "out"),
      quick = this.calm || now === LONG_AGO,
      asks = !this.log.classList.contains("out");
    if (!next) return;
    this.unfold(false);
    if (home) this.hang(home, quick ? LONG_AGO : now);
    for (const s of waits.reverse()) this.hang(s, LONG_AGO);
    next.state = "out";
    next.t0 = quick ? LONG_AGO : now + (home || asks ? 150 : 0); // first the old one sets off, or the invitation goes
    this.log.classList.add("out");
    this.log.classList.toggle("own", !next.q.first); // a photo of the visitor's own: the invitation has done its work
    this.log.classList.toggle("hangs", this.sheets.some((s) => s.state === "hung")); // from now on the rail of the phone needs its room
    this.words();
    if (this.calm && now !== LONG_AGO) next.li.animate([{ opacity: 0 }, { opacity: 1 }], 180);
    if (this.narrow) this.photos.scrollTo({ left: 0, behavior: quick ? "instant" : "smooth" });
  }
  hang(s, off) {
    this.sheets
      .filter((o) => o.state === "hung")
      .sort((a, b) => a.n - b.n)
      .forEach((o, i) => o.moves.push(off === LONG_AGO ? LONG_AGO : off + 100 + 30 * i));
    if (off !== LONG_AGO) {
      const ghost = s.words.cloneNode(true); // its words stay behind and fade
      ghost.style.top = 10 + this.H + 15 + "px";
      this.log.append(ghost);
      ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 120, fill: "forwards" }).onfinish = () => ghost.remove();
    }
    Object.assign(s, { state: "hung", n: 0, moves: [], off, lifted: false, rests: false });
    s.li.classList.add("hung");
  }
  inPile(s) {
    return s.state === "hung" && !this.narrow && !this.open && s.n + s.moves.length >= WALL.show;
  }
  // the pile of older photos: spread out, or a pile again
  unfold(open) {
    if (this.open === open) return;
    const pile = this.sheets.filter((s) => s.state === "hung" && s.n + s.moves.length >= WALL.show),
      inside = pile.some((s) => s.button === document.activeElement);
    this.open = open;
    this.more.setAttribute("aria-expanded", String(open));
    if (open) pile[0]?.button.focus({ preventScroll: true });
    else this.focusMore = inside; // as soon as the button is there again
    this.stage.wake();
  }

  // ---- every picture (reading.js). true: something still moves
  step(now) {
    const r = this.slot.getBoundingClientRect();
    if (!r.width) {
      // behind the door, or a still picture
      if (this.past) this.back({ atOnce: true }); // (an old photo pressed while the view was still on its way here, and then the door: the shelf had not had the say, so nobody had taken it back to now)
      return false;
    }
    if (!this.W) this.fit(); // fetched while the form was open
    const dt = clamp((now - this.was) / 1000, 0, 0.05),
      { director } = this.page,
      H = innerHeight;
    this.was = now;
    if ((!this.theme.moving && this.tone !== this.theme.dark) || !this.ink) {
      this.tone = this.theme.dark;
      this.ink = this.theme.ink; // the marks are drawn once more in the colours of the new light, one photo per picture
    }
    const [next] = this.sheets;
    if ((!next || next.state === "waits") && this.ready(r, now)) {
      if (next) this.feed(this.above(r) ? LONG_AGO : now);
      else this.first(this.shelf.openedHere);
    }
    const here = !this.gone && r.y < H * 0.62 && r.bottom > -260;
    // the slot has left the window, or the next place is about to take off: back to now, so that the goods stand again before anybody else needs the shelf
    if (this.past && now > this.grace && (this.narrow ? (director.from?.how ?? Infinity) - director.yNow < 0.15 * H || r.y > H : r.bottom < 0 || r.y > H * 0.62)) this.back();
    if (this.open && !here) this.unfold(false);
    let more = this.slide(here, dt);
    if ((r.y < H + 40 && r.bottom > -this.H - 200) || this.dy > this.high) more = this.draw(now, dt, r) || more;
    more = this.answer(now) || more;
    return more || !!this.turn;
  }
  get high() {
    return -(this.wall?.high ?? 260) - 20;
  }
  // how far the wall is up, in whole pixels of the screen
  get raised() {
    const k = devicePixelRatio || 1;
    return Math.round(this.dy * k) / k;
  }
  // the wall comes down when one is here and there is something on it, and goes up again when one leaves
  slide(here, dt) {
    const hung = !this.bare && this.sheets.some((s) => s.state === "hung"),
      goal = this.narrow || (here && hung) ? 0 : this.high,
      from = Math.max(this.high, this.dy);
    this.dy = this.calm || this.narrow ? goal : from + (goal - from) * (1 - Math.exp(-11 * dt));
    if (Math.abs(goal - this.dy) < 0.3) this.dy = goal;
    set(this.rail, "display", hung && this.dy > this.high ? "" : "none");
    set(this.rail, "top", this.narrow ? "" : `${(80 + this.raised).toFixed(2)}px`); // not by transform: a moved strip of steel (a gradient) is a drawing of its own kind for Chrome, it stood still for 0.17 s the first time
    return this.dy !== goal;
  }
  // a place on the wall (n: 0 the newest of the old ones; window pixels), or on the rail of the phone (counted from the corner of the log)
  spot(n, s) {
    const r = this.stiff ? 0 : s.own.tilt * (1 + 0.25 * (n % 3)),
      { W, narrow, photos } = this;
    if (narrow) return { x: this.old / 2 + n * (this.old + GAP) - photos.scrollLeft, y: photos.offsetTop + this.lies(s), s: this.old / W, r };
    const w = G.wallPlace(n, this.wall.left, this.wall.right, this.spread);
    return { x: w.x, y: w.y + 3 - s.own.drop, s: w.w / W, r };
  }
  lies(s) {
    return 5 - s.own.drop * 0.6;
  } // on the phone: how far the upper edge of a photo lies under the rail
  // where a sheet is now: the middle of its upper edge, how large, how far turned
  where(s, now, r) {
    const { W, H, narrow } = this,
      steady = this.stiff ? 0 : 1;
    if (s.state !== "hung") {
      const p = G.printing(s.state === "waits" ? 0 : Math.max(0, now - s.t0), H);
      return { home: true, p, x: W / 2, y: SHEET.drop + p.y, s: 1, r: p.out >= 1 ? -0.35 : 0, moves: s.state === "out" && now - s.t0 < SHEET.done + 600 };
    }
    const u = (now - s.off) / SHEET.fly,
      k = G.carry(u),
      b = this.spot(s.n, s),
      q = { ...b };
    if (u < 3) {
      const a = { x: W / 2, y: 10 + SHEET.drop, s: 1, r: -0.35 };
      if (!narrow) [a.x, a.y] = [a.x + r.x + 8, a.y + r.y];
      Object.assign(q, G.wayToWall(a, b, k), { lift: Math.sin(Math.PI * k), front: u < 1, moves: true });
      if (u < 1) q.y += 14 * Math.sin(Math.PI * clamp((u - 0.7) / 0.3)) * steady;
      q.r += G.swing(((u - 1) * SHEET.fly) / 1000, 2.4) * steady;
    }
    // the ones that hang already make room, one place each
    s.moves.forEach((t, i) => {
      const late = (now - t) / 1000,
        c = this.spot(s.n + i, s),
        d = this.spot(s.n + i + 1, s),
        g = G.push(late);
      for (const e of ["x", "y", "s", "r"]) q[e] += (d[e] - c[e]) * g;
      q.r += G.swing(late, -2.2) * steady;
      q.moves = true;
    });
    while (!narrow && s.moves.length && now - s.moves[0] > 900) {
      s.moves.shift();
      s.n++;
    }
    if (!narrow) q.y += this.raised * Math.min(1, k); // the wall may still be on its way down
    return q;
  }
  // On the phone the photos on the rail stand in the flow of the page, so that the browser swipes them. Only the one that flies there does not; when all have arrived it takes its place and the others have theirs
  settleRail(now) {
    const hung = this.sheets.filter((s) => s.state === "hung"),
      late = Math.max(...hung.filter((s) => !s.rests).map((s) => s.off));
    if (!hung.some((s) => !s.rests) || now - late < 1000) return;
    for (const s of hung) {
      s.n += s.moves.length;
      s.moves = [];
      s.rests = true;
      s.li.classList.add("rest");
    }
  }
  draw(now, dt, r) {
    const { W, H, narrow } = this,
      to = this.open ? 1 : 0;
    let more = this.spread !== to,
      painted = false,
      pile = 0,
      about = null;
    if (narrow) this.settleRail(now);
    const edge = this.sheets.some((s) => s.state === "out") ? null : this.sheets[0]; // the edge of the next sheet looks out of an empty slot only
    this.spread = this.calm || Math.abs(to - this.spread) < 0.002 ? to : mix(this.spread, to, 1 - Math.exp(-13 * dt));
    for (const s of this.sheets) {
      const q = this.where(s, now, r),
        hung = s.state === "hung",
        n = s.n + s.moves.length;
      if (hung && !narrow && n >= WALL.show) pile++;
      if (this.lean(s, hung && !narrow && (s.lifted || this.past === s) ? 1 : 0, dt)) more = true;
      q.r *= 1 - s.up;
      q.s *= 1 + 0.1 * s.up;
      q.y += 9 * s.up;
      if (q.moves) more = true;
      const x = s.rests && narrow ? q.x - this.spot(s.n, s).x : q.x - W / 2,
        y = s.rests && narrow ? this.lies(s) : q.y,
        curl = this.stiff ? 1 : q.home ? q.p.curl : 1.15 + 1.1 * (q.lift || 0) + 0.7 * s.up,
        bow = this.stiff ? 0 : 3.2 * curl;
      if (s.bow === "" || Math.abs(bow - s.bow) > 0.15) {
        s.bow = bow;
        s.paper.style.clipPath = `path("${G.sheetPath(W, H, s.seed, bow)}")`;
      }
      set(s.el, "--curl", curl.toFixed(2));
      set(s.el, "--s", q.s.toFixed(3));
      set(s.el, "transform", `translate(${x.toFixed(2)}px, ${y.toFixed(2)}px) rotate(${q.r.toFixed(3)}deg) scale(${q.s.toFixed(4)})`);
      set(s.el, "clipPath", q.home && q.p.out < 1 ? `inset(${(-q.y).toFixed(1)}px -40px -60px -40px)` : "none");
      set(s.el, "willChange", q.moves || s.speed ? "transform" : "auto");
      set(s.li, "zIndex", q.front || s.up > 0.02 ? 60 : q.home ? 40 : 30 - n);
      set(s.el, "pointerEvents", hung && q.moves ? "none" : ""); // a sheet that flies past under a resting pointer is not pointed at
      set(s.li, "visibility", hung && this.bare ? "hidden" : "");
      set(s.el, "opacity", s.state === "waits" && s !== edge ? 0 : "");
      const tab = this.inPile(s) ? -1 : 0;
      if (s.button.tabIndex !== tab) s.button.tabIndex = tab;
      if (hung && !narrow) this.sign(s, q, now);
      if (q.home) set(s.words, "opacity", s.state === "waits" ? 0 : q.p.words.toFixed(2));
      if (s.up > 0.02 && (!about || s.lifted)) about = s; // the one that is pointed at comes before the one the shelf shows
      // the photo: while it is printed anew in every picture, otherwise when the sheet has come to rest, one photo per picture
      const prints = s.state === "out" && q.p.marks < 400,
        steady = !q.moves && !s.speed;
      if (s.state !== "waits" && (prints || !painted) && (prints || steady || !s.key)) painted = this.paint(s, (W - 2 * this.rim) * q.s, q.home ? q.p.front : 1, q.home ? q.p.marks : 1e4) || painted;
      else if (painted) more = true;
    }
    if (!narrow) this.railEnds();
    this.invite(now);
    this.pileSays(pile);
    this.write(about);
    return more || painted;
  }
  // What hangs on the wall says by itself what it is, and that one can press it: the name, underlined like every button of the page, and what has happened. Without that one saw the same shelf three times, and nobody
  // found out that it goes back to that moment. Pointed at, the whole sentence with its time takes that place (write), and whatever words lie under that sentence give way
  sign(s, q, now) {
    const { cap, up } = s,
      { about } = this,
      wide = (this.W * q.s) / (1 + 0.1 * up), // (without the tenth it grows by when it is pointed at: the name stays where it is)
      left = q.x - wide / 2 + 3,
      end = left + Math.min(s.capWide || 0, wide),
      under = about && about !== s && end > this.saidAt - 6 && left < this.saidAt + this.saidWide + 12 ? 1 - Math.min(1, 1.4 * about.up) : 1,
      seen = (this.inPile(s) ? 0 : 1) * under * clamp((now - s.off - SHEET.fly) / 160) * clamp(1 - 1.6 * up);
    set(cap, "opacity", seen.toFixed(2));
    set(cap, "transform", `translate(${left.toFixed(1)}px, ${(q.y + this.H * q.s).toFixed(1)}px)`);
    // as wide as the photo over it: a long name under a small photo is set a little narrower, the letters keep their height
    const room = Math.round(wide - 3);
    if (s.capAt !== "" && Math.abs(room - s.capAt) < (q.moves ? 24 : 2)) return;
    const name = cap.firstElementChild;
    if (s.capAt === "" || !s.capWide) {
      name.style.fontStretch = cap.style.maxWidth = "";
      s.capWide = cap.offsetWidth;
    }
    s.capAt = room;
    name.style.fontStretch = s.capWide > room ? Math.max(75, Math.floor(100 - 130 * (1 - room / s.capWide))) + "%" : "";
    cap.style.maxWidth = room + "px";
  }
  // the rail goes as far as something hangs on it
  railEnds() {
    const ends = this.sheets.filter((s) => s.state === "hung").map((s) => [this.spot(s.n + s.moves.length, s), s.n + s.moves.length]).map(([q, n]) => (n < WALL.show || this.spread ? q.x + (this.W * q.s) / 2 : 0));
    const goal = Math.max(this.wall?.left ?? 0, ...ends) + 16;
    set(this.rail, "right", ends.length ? `${Math.max(0, innerWidth - goal).toFixed(0)}px` : "");
  }
  // pointed at: it comes forward a little, hangs straight, and says what it shows
  lean(s, to, dt) {
    if (s.up === to && !s.speed) return false;
    if (this.calm) [s.up, s.speed] = [to, 0];
    for (let i = Math.ceil(dt * 120); i > 0 && !this.calm; i--) {
      s.speed += ((to - s.up) * 481 - 32 * s.speed) / 120;
      s.up += s.speed / 120;
    }
    if (Math.abs(to - s.up) < 0.002 && Math.abs(s.speed) < 0.02) [s.up, s.speed] = [to, 0];
    return true;
  }
  // beside the pile: how many there are
  pileSays(pile) {
    const a = !this.narrow && pile && !this.bare ? clamp(1 - 2.5 * this.spread) : 0;
    set(this.more, "display", a > 0 ? "" : "none");
    if (a > 0) {
      const q = G.wallPlace(WALL.show - 1 + pile, this.wall.left, this.wall.right);
      if (this.many !== pile) this.more.textContent = `${pile} more`;
      this.many = pile;
      set(this.more, "opacity", a.toFixed(2));
      set(this.more, "transform", `translate(${(q.x + q.w / 2 + 14).toFixed(1)}px, ${(WALL.top + (q.w * this.H) / this.W / 2 - 20 + this.raised).toFixed(1)}px)`);
      if (this.focusMore) this.more.focus({ preventScroll: true });
      this.focusMore = false;
    }
  }
  // The invitation: under the empty slot; while only the photo of the first reading is there, under its words. As soon as something has been taken it has done its work, also while that photo still waits for somebody to see it
  invite(now) {
    const s = this.sheets.find((o) => o.state === "out"),
      t = s ? now - s.t0 : 0,
      own = this.sheets.some((o) => !o.q.first);
    set(this.ask, "opacity", own ? 0 : !s ? 1 : t < 0 ? clamp(-t / 120).toFixed(2) : clamp((t - SHEET.words) / 160).toFixed(2));
    if (!own) set(this.ask, "top", s && t >= 0 ? "calc(10px + var(--high) + 15px + var(--words) + 20px)" : "");
  }
  // the words of a photo that hangs, in one line under it
  write(s) {
    const { said } = this;
    if (this.narrow) s = this.past?.state === "hung" ? this.past : null;
    if (s && s !== this.about) this.caption(s);
    this.about = s;
    set(said, "opacity", !s ? 0 : this.narrow ? 1 : clamp(s.up * 1.4 - 0.3).toFixed(2));
    if (this.narrow) set(said, "transform", "");
    if (!s || this.narrow) return;
    const q = this.spot(s.n + s.moves.length, s),
      x = Math.max(this.wall.left - 16, Math.min(q.x - (this.W * q.s) / 2 + 3, innerWidth - 24 - this.saidWide));
    this.saidAt = x;
    set(said, "transform", `translate(${x.toFixed(1)}px, ${(q.y + 9 + this.H * q.s * 1.1 + 7 + this.raised).toFixed(1)}px)`);
  }
  caption(s) {
    this.said.replaceChildren();
    tellInto(this.said, s.q.lines, () => ", ");
    this.said.append(", " + ago(Date.now() - s.q.at));
    this.saidWide = this.said.offsetWidth;
  }

  // ---- The photo on the paper, in the pixels it is shown with, so that its lines are as thick as everywhere else. wide: page pixels; front: how much of it is there (0..1); ms: since the marks snapped on. Returns whether something was drawn
  paint(s, wide, front, ms) {
    const k = Math.min(2, Math.max(1.5, devicePixelRatio || 1)),
      w = Math.max(8, Math.round(wide * k)),
      h = Math.round(w / SHEET.ratio),
      key = [w, front.toFixed(3), ms < 0 ? -1 : Math.min(400, Math.round(ms)), this.tone].join();
    if (s.key === key) return false;
    s.key = key;
    const { cv, q } = s,
      c = cv.getContext("2d"),
      till = front >= 1 ? h : front * h;
    cv.width = w;
    cv.height = h;
    if (front <= 0) return true;
    let src = q.img,
      [a, b] = [src.width, src.height];
    for (let i = 0; a > 2.2 * w && i < 3; i++) {
      // halving keeps a small photo clean
      const t = document.createElement("canvas"),
        g = t.getContext("2d");
      t.width = Math.round(a / 2);
      t.height = Math.round(b / 2);
      g.imageSmoothingQuality = "high";
      g.drawImage(src, 0, 0, a, b, 0, 0, t.width, t.height);
      src = t;
      [a, b] = [t.width, t.height];
    }
    c.imageSmoothingQuality = a > w ? "high" : "low"; // larger with the finest smoothing would be one more thing for the graphics card to learn in the middle of the first print
    c.drawImage(src, 0, 0, a, b * (till / h), 0, 0, w, till);
    if (front < 1) {
      // the line of the reading, and the soft trail behind it
      const tall = 54 * k;
      c.imageSmoothingEnabled = false;
      c.drawImage(this.trail, 0, Math.round(till - tall), w, tall);
      c.imageSmoothingEnabled = true;
      c.fillStyle = this.ink.mark;
      c.fillRect(0, till - 2 * k, w, 2 * k);
    }
    if (ms >= 0) markPhoto(c, q.marks, w / q.w, k, wide < 125 ? 0.62 : wide < 240 ? 0.74 : 1, this.ink, q.news, ms);
    return true;
  }

  // ---- back to a moment. The goods fly to where they stood, the light turns back, then the six numbers of that reading stand on the shelf
  go(s) {
    if (this.past === s) return this.back({ focus: true });
    if (s.state === "waits") return;
    const { shop, reader } = this,
      { hand } = shop,
      now = performance.now();
    hand.cancel();
    reader.hold(true); // (a reading that had arrived brings its photo now, and that may push out the oldest one)
    if (!this.sheets.includes(s)) return reader.hold(false);
    this.present ??= this.rest(); // how the shelf really stands: kept until somebody touches it, so that another photo may be pressed while the goods still fly back
    this.past?.li.classList.remove("shown");
    this.past = s;
    this.marks.clear();
    this.asked = null;
    this.turn = { from: this.page.director.now.light.t, to: s.q.hour, at: now };
    this.since = now;
    // on a phone an older photo can be pressed where "How it works" is about to take off: there the shelf would be back at now in the next picture, and nothing seemed to happen. So the page goes back a little first
    const most = (this.page.director.from?.how ?? Infinity) - 0.15 * innerHeight - 12;
    if (this.narrow && this.page.director.yNow > most) {
      this.grace = now + 700;
      scrollTo({ top: most, behavior: this.calm ? "instant" : "smooth" });
    }
    s.li.classList.add("shown");
    document.documentElement.classList.add("past");
    this.shelf.hands.free = false; // a press on the picture means "back to now": nothing is taken from an earlier moment
    this.canvas.style.cursor = "";
    shop.point(null);
    this.then.hidden = false;
    if (this.narrow) this.numbersAre(s.q.result);
    this.age();
    hand.turnTo(s.q.snap);
    const { result } = s.q,
      word = (k) => `${PRODUCTS[k].name}: ${result[k] === null ? "" : result[k] + ", "}${STATES[stateOf(result[k])].word.toLowerCase()}.`,
      other = result.map((_, k) => k).filter((k) => result[k] !== reader.last[k]); // the numbers on the shelf are drawn: whoever hears the page is told what was different
    this.page.say([theShelf(Date.now() - s.q.at) + ".", ...other.map(word)].join(" "));
    this.stage.wake();
  }
  // and to now again. atOnce: nobody waits for goods that fly (the place is left, the window changes)
  back({ focus = false, atOnce = false } = {}) {
    const s = this.past,
      { hand } = this.shop;
    if (!s) return;
    this.leaveThen();
    this.turn = atOnce ? null : { from: this.page.director.now.light.t, to: null, at: performance.now() };
    hand.turnTo(this.present);
    if (atOnce) hand.settle();
    this.reader.hold(false);
    if (focus) s.button.focus({ preventScroll: true });
    if (!atOnce) this.page.say("Back to now");
    this.stage.wake();
  }
  leaveThen() {
    this.past.li.classList.remove("shown");
    this.past = null;
    this.asked = null;
    this.marks.clear();
    document.documentElement.classList.remove("past");
    this.shelf.hands.free = !!this.page.director.free;
    this.then.hidden = true;
    if (this.narrow && this.reader.last) this.numbersAre(this.reader.last);
  }
  // Somebody touches the shelf (shop.onTouch). true: that was no touch ("turn": these photos turn it), or it only meant "back to now"
  touched(kind) {
    if (kind === "turn") return true;
    if (this.past) {
      this.back();
      return true;
    }
    this.present = null;
    return false;
  }
  // a reading was broken off before its number had arrived: its photo is of no use
  forget() {
    this.wanted = this.shot = null;
  }
  // the light goes back with the goods, soft at both ends. t: the hour it is now
  hour(t) {
    const q = this.turn;
    if (!q) return this.past ? this.past.q.hour : t;
    const k = this.calm ? 1 : clamp((performance.now() - q.at) / 800);
    if (k >= 1) this.turn = null;
    return Math.round(mix(q.from, q.to ?? t, smooth(k)) * 400) / 400;
  }
  // on the phone the numbers right under the shelf are those of the moment it shows
  numbersAre(values) {
    this.numbers.forEach((el, k) => {
      const e = document.createElement("span");
      e.dataset.v = values[k] === null ? "–" : String(values[k]);
      e.append(...cells(e.dataset.v));
      el.dataset.state = stateOf(values[k]);
      el.querySelector(".n").replaceChildren(e);
    });
  }
  // ---- the shelf answers: the product a photo is about, or all six numbers of the moment it shows. true: still changing
  answer(now) {
    const { marks, shop, reader, past } = this;
    if (past) {
      if (this.asked !== past) {
        if (!shop.hand.quiet || now - this.since < 300) return true;
        this.asked = past;
        this.from = now;
        marks.start(shop, past.q.result);
      }
      const a = this.calm ? 1 : clamp((now - this.from) / 130);
      if (this.full !== past) marks.draw(() => 1e3, (k) => (past.q.result[k] ? 0 : a), () => a);
      this.full = a < 1 ? null : past;
      return a < 1;
    }
    this.full = null;
    const s = reader.busy || !reader.last ? null : this.sheets.find((o) => o.lifted && o.state !== "waits");
    if (s && this.asked !== s) {
      Object.assign(this, { asked: s, from: now, to: Infinity });
      marks.start(shop, reader.last);
    } else if (!s && this.asked && this.to === Infinity) this.to = now;
    if (!this.asked) return false;
    const off = reader.busy ? 0 : 1 - clamp((now - this.to) / 160),
      ms = this.calm ? 1e3 : now - this.from - 40,
      k = this.asked.q.news[0],
      same = shop.hand.count()[k] === reader.last[k]; // touched since the last reading: no number that would not fit
    if (off <= 0) {
      this.asked = null;
      marks.clear();
      return false;
    }
    marks.place();
    marks.draw(() => ms, (i) => (i === k ? off : 0), (i) => (i === k && same && ms > 130 ? off : 0));
    return ms < 400 || this.to < Infinity || !shop.hand.quiet;
  }

  // ---- the shelf loses the say, or gets it back (places/shelf.js)
  leave() {
    this.gone = true; // the wall goes up
    this.back({ atOnce: true });
    this.unfold(false);
    if (this.page.route.step) this.finish(); // behind the door nobody sees a sheet come out
    for (const s of this.sheets) s.lifted = false;
    this.asked = null;
    this.marks.clear();
  }
  enter() {
    this.gone = false;
  }
  // the photos on the wall are in the way of what is carried: one block from the rail to under their words (hands.js)
  walls() {
    if (this.narrow || this.bare || this.dy < -200 || !this.sheets.some((s) => s.state === "hung")) return [];
    const { left, high } = this.wall;
    return [[left - 16, 72, innerWidth - left + 16, high - 72]];
  }

  // ---- The very first print would stand still for a tenth to four tenths of a second, while the graphics card learns how to draw paper, shade, lines and tags. So it learns beforehand, on a sheet that is there with one
  // hundredth of its strength: first its pieces one by one, then a whole print. One new thing at a time, each in a quiet moment of its own, or the pauses would add up to one that can be felt
  async warm() {
    if (!this.W) return;
    const { W, H } = this,
      box = document.createElement("div"),
      img = document.createElement("canvas"),
      g = img.getContext("2d");
    img.width = 700;
    img.height = 438;
    g.fillStyle = this.theme.page;
    g.fillRect(0, 0, 700, 438);
    box.className = "trial";
    box.setAttribute("aria-hidden", "true");
    box.inert = true;
    box.style.cssText = this.log.style.cssText;
    box.innerHTML = `<div class="slot"></div><ol class="photos"></ol><i class="rail" style="position:absolute;top:${H + 40}px;left:0"></i>`;
    const b = { x: 40, y: 40, w: 60, h: 120 },
      at = [
        { k: 0, kind: "seen", count: 2, units: [{ box: b }, { box: { ...b, x: 90, y: 60 } }], block: null },
        { k: 1, kind: "none", count: 0, units: [], block: { ...b, x: 200 } },
        { k: 2, kind: "unseen", count: null, units: [], block: { ...b, x: 300 } },
      ].map((p, i) => ({ ...p, w: 24, spot: { x: 48 + 110 * i, y: 288 } })),
      q = { img, w: 560, h: 350, news: [0, 1, 2], marks: { at, face: { x: 300, y: 60, w: 40, h: 90 } }, lines: [["Slide", "ran out"]], at: Date.now() },
      s = this.sheet(q, box.querySelector("ol")),
      parts = [...s.el.querySelectorAll("i, .paper, .print")],
      hide = (list) => list.forEach((e) => (e.style.visibility = "hidden")),
      oneByOne = (list) => list.map((e) => () => (e.style.visibility = ""));
    s.li.classList.add("shown");
    this.tone ??= this.theme.dark;
    this.ink ??= this.theme.ink;
    hide(parts);
    // how far out, how much of the photo, the marks, how large; and whether it moves: a turned and scaled sheet on a layer of its own is one thing to learn, the same sheet at rest another
    const show = ([out, front, ms, k, moves]) => {
      const y = -H * (1 - out);
      s.paper.style.clipPath = `path("${G.sheetPath(W, H, 2, 4 - out)}")`;
      s.el.style.setProperty("--curl", (1.2 - out / 9).toFixed(2));
      s.el.style.willChange = moves ? "transform" : "auto";
      s.el.style.transform = `translate(0px, ${y}px) rotate(${k < 1 ? 5 * k : out < 1 ? 0 : -0.35}deg) scale(${k})`;
      s.el.style.clipPath = out < 1 ? `inset(${(-y).toFixed(1)}px -40px -60px -40px)` : "none";
      s.words.style.opacity = front;
      s.el.style.opacity = k < 0.5 ? 0.45 : "";
      this.paint(s, (W - 2 * this.rim) * k, front, ms);
    };
    show([0.5, 0, -1, 1, 1]);
    document.body.append(box);
    const states = [[0.7, 0.05, -1, 1, 1], [0.86, 0.25, -1, 1, 1], [1, 0.7, -1, 1, 1], [1, 1, 40, 1, 1], [1, 1, 900, 0.9, 1], [1, 1, 900, 0.7, 1]],
      atRest = () => {
        hide(parts); // turned, small and without a layer of its own every piece is new once more
        show([1, 1, 900, 0.44, 0]);
      };
    for (const step of [...oneByOne(parts), ...states.map((o) => () => show(o)), atRest, ...oneByOne(parts)]) {
      await pause(50);
      await this.page.quiet.turn();
      if (this.stage.lost) break;
      step();
    }
    await pause(80);
    box.remove();
  }
}

// a style is only written when it is another one
function set(e, name, value) {
  const c = (e.written ??= {});
  if (c[name] === value) return;
  c[name] = value;
  if (name.startsWith("--")) e.style.setProperty(name, value);
  else e.style[name] = value;
}
// How the light of the window (from the left) falls on a sheet that bends towards the visitor at its lower end: on the bare paper, and much weaker over the print, so the photo keeps its colours. Two small pictures for each,
// made once, number by number: what is always there, and what grows with the curl of the lower end (as it is at 1.2; css/changed.css, .curl).
// As gradients they were the dearest thing of the whole page: two over each other on a sheet held it for 0.1 to 0.25 s, once lying flat and once turned, while the graphics card learned them; and no half of them was cheaper. Pictures it knows already
// [strength, where it ends]: dark along the upper edge | [begins, strength, where it is strongest, where it ends]: white where the paper turns to the light | dark at the lower end | [white from the left, until], [from, dark at the right]
const BEND = [[0.16, 0.05], [0.6, 0.55, 0.82, 0.92], 0.15, [0.35, 0.3], [0.7, 0.06]],
  GLOSS = [[0.13, 0.04], [0.68, 0.1, 0.84, 0.93], 0.1, [0.05, 0.24], [0.78, 0.05]];
function falls([[top, topEnd], [from, white, at, until], foot, [left, leftEnd], [rightFrom, right]]) {
  const w = 64,
    h = 192,
    high = 0.655, // of its width
    turn = (97 * Math.PI) / 180,
    dx = Math.sin(turn),
    dy = -Math.cos(turn),
    up = (v, a, b) => Math.min(1, Math.max(0, (v - a) / (b - a)));
  return [0, 1].map((curl) => {
    const c = Object.assign(document.createElement("canvas"), { width: w, height: h }),
      g = c.getContext("2d", { willReadFrequently: true }),
      d = g.createImageData(w, h);
    for (let y = 0, i = 0; y < h; y++)
      for (let x = 0; x < w; x++, i += 4) {
        const v = (y + 0.5) / h,
          u = (((x + 0.5) / w - 0.5) * dx + (v - 0.5) * high * dy) / (dx + high * dy) + 0.5;
        let light, dark;
        if (curl) {
          light = 1.2 * white * (v < at ? up(v, from, at) : up(v, until, at));
          dark = 1.2 * foot * up(v, until, 1);
        } else {
          // the shade along the upper edge lies over the light from the left
          const t = top * up(v, topEnd, 0);
          light = left * up(u, leftEnd, 0) * (1 - t);
          dark = right * up(u, rightFrom, 1) * (1 - t) + t;
        }
        const a = light + dark,
          k = a ? light / a : 0;
        d.data.set([10 + 245 * k, 25 + 230 * k, 35 + 220 * k, 255 * a].map(Math.round), i);
      }
    g.putImageData(d, 0, 0);
    return c;
  });
}
// the trail behind the line that draws the photo: a small picture, made once, dot by dot, and laid on without smoothing. A gradient would be one more thing for the graphics card to learn in the middle of the first print
function softTrail() {
  const n = 108,
    t = Object.assign(document.createElement("canvas"), { width: 4, height: n }),
    c = t.getContext("2d", { willReadFrequently: true }),
    d = c.createImageData(4, n);
  for (let i = 0; i < d.data.length; i += 4) d.data.set([255, 250, 240, Math.round((191 * (Math.floor(i / 16) + 0.5)) / n)], i);
  c.putImageData(d, 0, 0);
  return t;
}
