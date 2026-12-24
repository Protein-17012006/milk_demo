// On a telephone the picture is a frame of 58 % of the window that stands in the flow of the page. The closing and the door want the whole window. If the frame grew, the page would jump by 350 px:
// so the frame stays, and only the canvas in it grows, downwards, over the frame's lower edge (css/closing.css: canvas.long, .tall). All views are counted from the upper left corner, so nothing in the picture moves; only the
// lens has to know the new height. Afterwards the long canvas stays for a while, cut off by its frame, and becomes short again in a quiet moment.
const RAD = Math.PI / 180;
const refit = (v, a, b) => (v && v.fov ? { ...v, fov: (2 * Math.atan(Math.tan((v.fov * RAD) / 2) * (b / a))) / RAD } : v);
const VIEWS = ["shelf", "side", "eye", "people"],
  flat = () => document.documentElement.classList.contains("flat"); // a very low window (css/phone.css): there the picture goes away with the page, and nothing grows

export class Tall {
  static of(page) {
    return (page.tall ??= new Tall(page));
  }
  constructor(page) {
    this.page = page;
    this.h = 0; // the height of the long canvas, 0: it is as high as its frame
    addEventListener("resize", () => {
      // main.js has measured the window by now and set the picture to the size of the frame; whoever needs it long makes it so again in the next picture (step of closing and door)
      this.h = 0;
      this.page.stage.canvas.classList.remove("long");
    });
    page.stage.over.push(() => this.watch()); // (after every picture: who has the say now?)
  }
  // is there a picture that stays in the window at all?
  get can() {
    return !flat();
  }
  get wanted() {
    const l = this.page.director.lead?.id;
    return l === "closing" || l === "door";
  }
  // Growing takes the card some 80 ms on a telephone. So it is done beforehand, in a quiet moment while one still reads "People" (its frame cuts it off, nobody sees it), and undone when one has gone up again
  watch() {
    const { director, quiet, shop } = this.page,
      l = director.lead?.id,
      near = l === "people" || this.wanted;
    if (near ? this.h : !this.h) return;
    if (!near) return this.release();
    if (this.coming || !shop.layout.narrow || flat()) return;
    this.coming = true;
    quiet.add(() => {
      this.coming = false;
      if (director.lead?.id !== "people" || director.places.people.who?.here || !this.grow()) return;
      this.now();
    });
  }
  // in the same moment, or the canvas would be empty for one picture
  now() {
    const { stage } = this.page;
    stage.render();
    stage.draw = true;
    stage.wake();
  }
  // sees to it that the canvas is long. In the first picture of a flight, never while a cross-fade runs (the old picture has the old size)
  grow() {
    const { stage, shop } = this.page;
    if (!shop.layout.narrow || flat()) return true;
    if (stage.fade || (this.h && this.h === stage.h)) return !!this.h;
    stage.canvas.classList.add("long");
    this.set((this.h = stage.canvas.getBoundingClientRect().height));
    return true;
  }
  set(h) {
    const { page } = this,
      { stage, director, views } = page,
      a = stage.h;
    if (Math.abs(a - h) < 0.5) return;
    stage.resize(stage.w, h);
    page.views = { ...views, ...Object.fromEntries(VIEWS.map((n) => [n, refit(views[n], a, h)])) };
    if (stage.view) stage.look(refit(stage.view, a, h));
    if (director.now) director.now = { ...director.now, view: refit(director.now.view, a, h) };
    if (director.way?.start) director.way.start = { ...director.way.start, view: refit(director.way.start.view, a, h) };
    director.seen = "";
    stage.draw = true;
    page.recount?.();
  }
  // nobody needs it any more: the frame cuts it off at once, it becomes short when nothing moves
  release() {
    if (!this.h || this.going) return;
    this.going = true;
    this.page.quiet.add(() => {
      this.going = false;
      if (!this.h || this.wanted || this.page.director.lead?.id === "people") return;
      const { stage, holder } = this.page;
      this.h = 0;
      stage.canvas.classList.remove("long");
      this.set(holder.getBoundingClientRect().height);
      this.now();
    });
  }
}
