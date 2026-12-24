// Sentences that more than one part of the page says: one place for them, so that they read alike everywhere and can be changed in one line.
import { stateOf } from "./model.js";

// ---- Time. Every sentence of the page about time comes from here. ms: how long ago; nothing: just now
export const ago = (ms = 0) => {
  const m = Math.floor(ms / 60000);
  return m < 1 ? "just now" : m === 1 ? "a minute ago" : m < 60 ? `${m} minutes ago` : "over an hour ago";
};
// alone, under a photo: "Just now", "3 minutes ago"
export const since = (ms) => {
  const t = ago(ms);
  return t[0].toUpperCase() + t.slice(1);
};
// over the list, under the shelf on a phone, on the drawn telephones (there: shelf.text, or the second argument of page.onReading, so that all of them say the same)
export const lastReading = (ms) => `Last reading: ${ago(ms)}`;
// while the shelf shows an earlier moment (What changed)
export const theShelf = (ms) => (ago(ms) === "just now" ? "The shelf a moment ago" : `The shelf ${ago(ms)}`);
// somebody has touched the shelf: the numbers are still those from before
export const AGAIN = "The camera looks again when you stop";

// ---- What a reading has found about one product, in the words of the site itself: "Slide Cheese " + saying(2, 0)
export function saying(before, now) {
  const a = stateOf(before),
    b = stateOf(now),
    many = `${now} on the shelf`;
  if (now === null) return "is not in view";
  if (before === null) return b === "out" ? "is out of stock" : `is in view again: ${many}`;
  if (b === "out") return "ran out";
  if (a === "out") return `came back: ${many}`;
  if (b === "low" && now < before) return `is low: ${now} left`;
  return now > before ? `restocked by ${now - before}: now ${now}` : `went down by ${before - now}: ${now} left`;
}
// the same in fewer words, for the one line under the shelf on a phone
export const short = (before, now) => (now === null ? ": not in view" : now === 0 ? (before === null ? ": out of stock" : " ran out") : now < before ? `: ${now} left` : `: now ${now}`);
// which of several changes is told first: what is not in view, what ran out, what is low, then the rest
export const weight = (n) => ({ hidden: 3, out: 2, low: 1, in: 0 })[stateOf(n)];

// ---- What the screen reader hears after a reading. names: of the products, before: null at the first one, full: what stood there at the start
const IS = { hidden: "is not in view", out: "is out of stock", low: "is low" };
export function heard(names, result, before, full) {
  if (!before) {
    const odd = result.map((n, k) => [names[k], IS[stateOf(n)]]).filter((q) => q[1]);
    if (!odd.length) return "First reading. Everything is in stock.";
    return `First reading. ${odd.map((q) => q.join(" ")).join(", ")}${odd.length < names.length ? ", the others are in stock" : ""}.`;
  }
  const changed = result.map((_, k) => k).filter((k) => result[k] !== before[k]);
  if (changed.length > 3 && result.every((n, k) => n === full[k])) return `${lastReading()}. Everything is back.`;
  const one = (k) => `${names[k]}: ${result[k] === null ? "" : result[k] + ", "}${{ in: "in stock", low: "low", out: "out of stock", hidden: "not in view" }[stateOf(result[k])]}.`;
  return `${lastReading()}. ${changed.length ? changed.map(one).join(" ") : "Nothing changed."}`;
}

// and at once, when somebody has pressed a button of the list: the camera looks again only seconds later, and whoever does not see the goods fly would hear nothing until then. units: [[2, "Slide Cheese"], ...]
export const basket = (units) => (units.length ? `In your basket: ${units.map((u) => u.join(" ")).join(", ")}.` : "Your basket is empty.");

// ---- What the hand is asked to do
export const TAKE = "Take something off the shelf."; // beside the can it points at
export const TAP = "Tap a product to take it."; // on a phone: nothing points there, and there is no pointer
export const COVER = "Put the box over a product."; // the second invitation, beside the box
// The button in the corner.
// They are twice as long, and the light of the shop window keeps off all words (three/light.js, wordBoxes): look at the first screen again after a change, and tell the scripts that click "Cover a product"
export const BOX = { first: "Cover a product", next: "Cover the next one", off: "Take the box off" };
export const UNCOVER = "Uncover"; // in the row of the covered product: there is only room for a short word between its name and its number
