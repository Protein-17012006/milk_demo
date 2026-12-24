// The visitor's hands: pointer and finger on the picture itself (wire in hand/hand.js), and the same actions in the list, on the buttons and with the keyboard.
import { PRODUCTS } from "./shop.js";
import { TAKE, TAP, COVER, BOX, UNCOVER, basket } from "./words.js";
import { wire } from "./hand/hand.js";

export class Hands {
  constructor(shop, holder) {
    this.shop = shop;
    this.holder = holder;
    this.canvas = holder.querySelector("canvas");
    this.free = true;
    this.more = () => [];
    this.say = () => {}; // for those who hear the page (places/shelf.js)
    const $ = (q) => document.querySelector(q);
    this.all = $(".all-back");
    this.box = $(".box-step"); // null without the box (config.mjs)
    this.hint = $(".hint");
    this.tray = $(".tray-list");
    this.rows = [...document.querySelectorAll(".rows [data-row]")];
    this.cells = $(".cells");
    this.rows.forEach((el, k) => {
      const b = el.querySelector(".take");
      b.addEventListener("click", () => {
        shop.take(k);
        shop.point(k);
        this.tell();
      });
      for (const [on, off] of [
        ["pointerenter", "pointerleave"],
        ["focus", "blur"],
      ]) {
        b.addEventListener(on, () => shop.point(k));
        b.addEventListener(off, () => shop.point(null));
      }
    });
    [...this.cells.children].forEach((el, k) => el.addEventListener("click", () => shop.take(k)));
    this.all.addEventListener("click", () => {
      const mine = document.activeElement === this.all;
      shop.allBack();
      if (mine) (this.box ?? this.rows[0].querySelector(".take")).focus();
      this.tell([]); // (they fly home one after the other)
    });
    this.box?.addEventListener("click", () => shop.stepBox());
    this.attach();
  }
  // A newly built shelf has a new hand.
  attach() {
    this.off?.();
    this.off = wire(this.shop.hand, this.canvas, { free: () => this.free, wake: () => this.shop.stage.wake() });
    this.refresh(true);
  }
  // The words of the page are walls for what is carried: where they are now (they move when the page is scrolled and when the list grows).
  walls() {
    const s = this.holder.getBoundingClientRect();
    this.shop.hand.words = [...document.querySelectorAll("h1, .lead, .button, .reading .when, .reading .rows li, .drawing, .tools button")]
      .filter((e) => e.offsetParent && !e.hidden)
      .map((e) => {
        const r = e.getBoundingClientRect();
        return [r.x - s.x, r.y - s.y, r.width, r.height];
      });
    this.shop.hand.words.push(...this.more()); // the photos on the wall (changes.js)
    return this.shop.hand.words;
  }
  // The invitation stands on the empty floor above what it is about: first a can, and once that has been read, the box. On a phone each number stands under its lane, and the invitation over the can, too, where the window
  // leaves it room (90 px between the button and the lid): a shopkeeper read nothing under the basket, and took the six numbers for those of the basket. In a lower window it stands in the line over the numbers
  place(view, narrow) {
    const { shop, hint, cells } = this,
      { stage, layout: L } = shop,
      was = stage.view,
      at = (x, y, z) => stage.project({ x, y, z, isVector3: true }),
      // the upper edge of the lid the line points at: the can furthest back in the lane of the yellow ones
      lid = () => {
        const z = L.zones[1],
          [x, , back] = L.spot(z, z.lanes - 1, Math.ceil(z.n / z.lanes) - 1),
          p = at(x, 2.3, back);
        return { x: p.x, y: p.y - 0.375 * view.s * Math.sin((view.pitch * Math.PI) / 180) };
      },
      stand = (top, edge) => {
        const room = Math.max(0, top.x + hint.offsetWidth + edge - stage.w); // near the edge of the window the words move over, their line stays where it points
        hint.style.left = (top.x - room).toFixed(0) + "px";
        hint.style.setProperty("--lead", room.toFixed(0) + "px");
        hint.style.top = (top.y - 5).toFixed(0) + "px";
      };
    this.placed = [view, narrow];
    this.room();
    stage.look(view);
    if (narrow) {
      const front = L.board.z + L.board.d / 2,
        edge = L.zones.map((z) => at(z.x1, -0.3, front).x),
        left = at(L.zones[0].x0, -0.3, front).x;
      cells.style.gridTemplateColumns = edge.map((x, k) => `${(x - (k ? edge[k - 1] : left)).toFixed(1)}px`).join(" ");
      cells.style.marginLeft = left.toFixed(1) + "px";
      const top = lid(),
        intro = document.querySelector(".intro").getBoundingClientRect(),
        button = document.querySelector(".intro .button").getBoundingClientRect(); // (both go along with the page; the picture itself may stand still at the top already)
      if (intro.height) {
        const { classList } = document.documentElement,
          beside = intro.bottom + 2 + top.y - button.bottom >= 90 && !classList.contains("larger") && !classList.contains("flat"),
          into = beside ? this.holder : this.holder.querySelector(".strip");
        if (hint.parentNode !== into) into.prepend(hint);
        this.until = beside ? intro.bottom + scrollY - 64 : Infinity;
        if (beside) stand(top, 20);
        else hint.style.cssText = "";
      }
      this.aside(scrollY);
    } else {
      this.until = Infinity;
      this.aside(0);
      stand(this.second ? at(L.boxHome[0] - 0.2, L.box.h, -L.box.d / 2) : lid(), parseFloat(getComputedStyle(document.querySelector(".hero")).paddingRight));
    }
    if (was) stage.look(was);
  }
  // On a phone the picture stops at the top of the window, and there `Log in` stands in the corner: before that the invitation over the can has gone. y: how far the page is scrolled
  aside(y) {
    const gone = y > this.until;
    if (gone !== this.gone) this.hint.classList.toggle("gone", (this.gone = gone));
  }
  // "Take one" appears between a name and its number, but only in the rows that have room for it: in windows narrower than about 1500 px the longer names leave none
  room() {
    const free = this.rows.map((el) => el.querySelector(".n").getBoundingClientRect().right - 18 - el.querySelector(".name").getBoundingClientRect().right);
    free.forEach((px, k) => this.rows[k].classList.toggle("tight", px < 13 + 70 + 8));
  }
  // step 1: take something; step 2: the box. While the second stands beside the box, the button that does the same goes under (css/hero.css, .asked): one invitation at a time. The keyboard still finds it
  invite(second) {
    this.second = second;
    this.box?.classList.toggle("asked", second);
    this.hint.textContent = second ? COVER : this.shop.layout.narrow ? TAP : TAKE;
    this.hint.hidden = false;
    if (this.placed) this.place(...this.placed);
  }
  // it has been heard: something is touched
  heard() {
    this.hint.hidden = true;
    this.box?.classList.remove("asked");
  }
  // What is in the basket now, said aloud after a press on a button
  tell(tray = this.shop.model.inTray()) {
    const key = PRODUCTS.map((_, k) => tray.filter((u) => u.product === k).length);
    if (String(key) === this.told) return; // nothing left to take
    this.told = String(key);
    this.say(basket(PRODUCTS.flatMap((p, k) => (key[k] ? [[key[k], p.name]] : []))));
  }
  // The words on the buttons follow what stands where.
  refresh(again) {
    const m = this.shop.model,
      tray = m.inTray(),
      goal = m.goal;
    if (again) this.key = null;
    const have = PRODUCTS.map((_, k) => tray.filter((u) => u.product === k)),
      key = have.map((h) => h.length).join() + "|" + goal;
    if (key === this.key) return;
    this.key = key;
    this.all.hidden = !tray.length && goal === null;
    if (this.box) this.box.textContent = goal === null ? BOX.first : goal === 0 ? BOX.off : BOX.next;
    this.rows.forEach((el, k) => {
      const says = goal === k ? UNCOVER : m.count(k) ? "Take one" : "None left";
      el.querySelector(".do").textContent = says;
      el.querySelector(".take").setAttribute("aria-label", `${says}: ${PRODUCTS[k].name}`);
    });
    const was = document.activeElement?.dataset?.back;
    this.tray.replaceChildren(
      ...have.flatMap((h, k) =>
        (h.length
          ? [Object.assign(document.createElement("button"), { type: "button", textContent: `Put one back: ${PRODUCTS[k].name}`, onclick: () => (this.shop.back(k), this.tell()) })]
          : []
        ).map((b) => {
          b.dataset.back = k;
          return b;
        }),
      ),
    );
    if (was) (this.tray.querySelector(`[data-back="${was}"]`) || (this.all.hidden ? (this.box ?? this.rows[0].querySelector(".take")) : this.all)).focus();
  }
}
