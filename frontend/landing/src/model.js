// What stands where, as the reading, the list and the story ask for it. Everything is moved and known by the hand (hand/hand.js); here it is only put into words.
class Unit {
  constructor(id, product, kind, lane, row) {
    Object.assign(this, { id, product, kind, first: { lane, row }, hidden: false });
  } // first: where it stood at the start
  get where() {
    return this.h.where === "shelf" || this.h.where === "home-bound" ? "shelf" : "tray";
  } // on its way home counts as standing there, in the hand counts as taken
  get lane() {
    return this.h ? this.h.lane.lane : this.first.lane;
  }
  get row() {
    return this.h ? this.h.lane.units.indexOf(this.h) : this.first.row;
  }
  get loose() {
    return this.h.where !== "shelf";
  } // in the basket, in the hand or in the air: it is no upright post in its lane
}
export class Model {
  constructor(products, layout) {
    this.products = products;
    this.layout = layout;
    this.units = [];
    products.forEach((p, product) => {
      const { lanes, n: many } = layout.zones[product];
      for (let n = 0; n < many; n++) this.units.push(new Unit(this.units.length, product, p.kind, n % lanes, Math.floor(n / lanes)));
    });
  }
  bind(hand) {
    this.hand = hand;
    this.units.forEach((u, i) => {
      u.h = hand.units[i];
    });
  }
  get covered() {
    return this.hand.box.covers;
  } // which product the box stands over
  get goal() {
    return this.hand.box.goal;
  } // and where it is wanted: the words on the buttons follow this at once
  onShelf(product) {
    return this.units.filter((u) => u.product === product && u.where === "shelf");
  }
  inTray() {
    return this.units.filter((u) => u.where === "tray");
  }
  count(product) {
    return this.onShelf(product).length;
  }
  // The unit a hand would take next: in front, from the fuller lane.
  next(product) {
    const h = this.hand.next(product);
    return h && this.units[h.id];
  }
}

// What a reading says about a number of units (null: the camera cannot see that place).
export function stateOf(n) {
  return n === null ? "hidden" : n === 0 ? "out" : n <= 2 ? "low" : "in";
}
export const STATES = {
  in: { word: "In stock", says: "There are units on the shelf." },
  low: { word: "Low", says: "Almost gone." },
  out: { word: "Out of stock", says: "None left." },
  hidden: { word: "Not in view", says: "The camera cannot see that place, so we do not guess." },
};
