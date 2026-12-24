// Unit tests for what Category lists, finds and says about one product (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiProduct } from "./api-types";
import { aboutText, closeWindow, findProduct, heldDetail, linesOf, matches, openWindow, photoNote, splitList } from "./category-list.ts";
import { productHref } from "./links.ts";

/** A product as a viewer gets it: none of the team's fields. */
const product = (over: Partial<ApiProduct> = {}): ApiProduct => ({
  sku_id: "Slide Cheese 145g",
  sku_name: "Slide Cheese 145g",
  sku_name_en: null,
  brand: "Slide",
  manufacturer: "Kinh Do",
  category: "Snacks",
  subcategory: "Potato Crisps",
  pack_type: "Can",
  pack_size: "150 g",
  barcode: null,
  image_url: null,
  in_sku_master: true,
  unit_count: 3,
  stores_available: 1,
  stores_total: 1,
  capture_timestamp: "2026-12-18T16:40:00+07:00",
  in_shelf_plan: true,
  stock_status: "IN_STOCK",
  ...over,
});
const named = (name: string, over: Partial<ApiProduct> = {}) => product({ sku_id: name, sku_name: name, ...over });
const now = new Date("2026-12-23T09:00:00+07:00");

test("products stand under brand and line, A to Z, with a total from two plan products on", () => {
  const lines = linesOf([
    named("Slide Original 145g", { unit_count: 2 }),
    named("TH true MILK 180ml", { brand: "TH true MILK", subcategory: "Fresh Milk" }),
    named("Slide Cheese 145g", { unit_count: 10 }),
  ]);
  assert.deepEqual(
    lines.map((l) => [l.label, l.items.map((p) => p.sku_name), l.units]),
    [
      ["Slide · Potato Crisps", ["Slide Cheese 145g", "Slide Original 145g"], 12],
      ["TH true MILK · Fresh Milk", ["TH true MILK 180ml"], null],
    ]
  );
});

test("a line's total leaves out what is not in view or off the plan, and is not told when nothing is seen", () => {
  const away = { stock_status: "NOT_IN_VIEW" as const, unit_count: 9 };
  const off = { in_shelf_plan: false, stock_status: null, unit_count: 7 };
  assert.equal(linesOf([named("A", { unit_count: 4 }), named("B", away), named("C", off)])[0].units, 4);
  assert.equal(linesOf([named("A", away), named("B", away)])[0].units, null);
  assert.equal(linesOf([named("A"), named("C", off)])[0].units, null);
});

test("a line without a subcategory takes the category, and Other without either", () => {
  assert.equal(linesOf([product({ subcategory: null })])[0].label, "Slide · Snacks");
  assert.equal(linesOf([product({ brand: null, subcategory: null, category: null })])[0].label, "Other");
});

test("off the plan only what is surely seen joins the list; without a plan everything does", () => {
  const off = { in_shelf_plan: false, stock_status: null };
  const items = [
    named("planned", { unit_count: 0, stock_status: "OOS" }),
    named("seen", off),
    named("doubtful", { ...off, is_flagged: true }),
    named("gone", { ...off, unit_count: 0 }),
  ];
  const { list, rest } = splitList(items);
  assert.deepEqual(list.map((p) => p.sku_id), ["planned", "seen"]);
  assert.deepEqual(rest.map((p) => p.sku_id), ["doubtful", "gone"]);
  const noPlan = splitList([named("a", off), named("b", { ...off, unit_count: 0 })]);
  assert.deepEqual([noPlan.list.length, noPlan.rest.length], [2, 0]);
});

test("search needs no accents or capitals, and every word", () => {
  const milk = named("TH true MILK Sữa Tươi Tiệt Trùng 180ml (Có đường + Ít đường)", { brand: "TH true MILK", manufacturer: "TH" });
  assert.equal(matches(milk, "sua", false), true);
  assert.equal(matches(milk, "IT DUONG 180ml", false), true);
  assert.equal(matches(milk, "sua cheese", false), false);
  assert.equal(matches(milk, "  ", false), true);
  assert.equal(matches(product({ sku_name_en: "Cheese crisps" }), "kinh do potato cheese", false), true);
});

test("a missing barcode matches nothing, and codes are searched for the team only", () => {
  assert.equal(matches(product(), "bar", true), false);
  assert.equal(matches(product(), "null", true), false);
  const coded = product({ barcode: "8934680000001", model_alias: "slide_che" });
  assert.equal(matches(coded, "893468", true), true);
  assert.equal(matches(coded, "slide_che", true), true);
  assert.equal(matches(coded, "893468", false), false);
});

test("a name with &, brackets and accents survives the address and finds its product", () => {
  const names = ["TH true MILK Sữa Tươi Tiệt Trùng 180ml (Có đường + Ít đường)", "Slide Hot & Spicy 160g"];
  const items = names.map((n, i) => product({ sku_id: `id-${i}`, sku_name: n }));
  names.forEach((name, i) => {
    const asked = new URL(productHref(name), "https://site.test").searchParams.get("product");
    assert.equal(asked, name);
    assert.equal(findProduct(items, asked as string), items[i]);
  });
  assert.equal(findProduct(items, "id-1"), items[1]);
  assert.equal(findProduct(items, "No such product"), null);
});

test("what a product is, in one line, leaving out what is not known", () => {
  assert.equal(aboutText(product()), "Snacks / Potato Crisps · Can, 150 g · Kinh Do");
  assert.equal(aboutText(product({ subcategory: null, pack_type: null, manufacturer: null })), "Snacks · 150 g");
  assert.equal(aboutText(product({ category: null, subcategory: null, pack_type: null, pack_size: null, manufacturer: null })), "");
});

const note = (over: Partial<Parameters<typeof photoNote>[0]>) =>
  photoNote({ units: 3, status: "IN_STOCK", notInView: null, numbered: true, shown: 3, takenAt: "2026-12-18T16:35:00+07:00", ...over }, now);

test("the note under the photo says why the photo and the number differ", () => {
  assert.equal(note({}), null);
  assert.equal(note({ shown: 5, units: 3 }), "A count comes from three photos, so one photo can show more or fewer.");
  assert.equal(note({ units: 0, shown: 2, status: "OOS" }), "Last seen in this photo, 16:35, 18 Dec.");
  assert.equal(note({ units: 0, shown: 0, status: "OOS" }), null);
});

test("a product not in view says since when, and that the photo is the last that saw it", () => {
  const away = { status: "NOT_IN_VIEW" as const, notInView: { since: "2026-12-23T08:15:00+07:00" } };
  assert.equal(note({ ...away, takenAt: "2026-12-23T08:10:00+07:00" }), "Not in view since 08:15. Last seen in this photo, 08:10.");
  assert.equal(note({ ...away, shown: 0 }), "Not in view since 08:15.");
});

test("a card that shows no number says nothing about the number above", () => {
  assert.equal(note({ numbered: false, units: 1, shown: 3 }), null);
  assert.equal(note({ numbered: false, units: 0, shown: 2 }), "Last seen in this photo, 16:35, 18 Dec.");
});

test("while a reading is being corrected only a link of that same reading takes its place", () => {
  const detail = (reading_id: string, link: string) => ({ cv_output: { reading_id, link } });
  const held = detail("RD-1", "old");
  assert.equal(heldDetail(held, detail("RD-2", "new"), true), held);
  assert.deepEqual(heldDetail(held, detail("RD-1", "new"), true), detail("RD-1", "new"));
  assert.deepEqual(heldDetail(held, detail("RD-2", "new"), false), detail("RD-2", "new"));
  assert.deepEqual(heldDetail(null, detail("RD-2", "new"), true), detail("RD-2", "new"));
});

/** A browser history that only notes what was asked of it. */
function fakeHistory(state: unknown = null) {
  const asked: unknown[][] = [];
  return {
    asked,
    state,
    pushState: (s: unknown, _: string, url?: string | URL | null) => void asked.push(["push", s, url]),
    replaceState: (s: unknown, _: string, url?: string | URL | null) => void asked.push(["replace", s, url]),
    back: () => void asked.push(["back"]),
  };
}

test("a window opens once, however often it is asked for", () => {
  const history = fakeHistory();
  openWindow(history, "/category/", productHref("A"));
  openWindow(history, productHref("A"), productHref("A"));
  assert.deepEqual(history.asked, [["push", { fromList: true }, productHref("A")]]);
});

test("closing goes back when the list opened the window, so Back does not open it again", () => {
  const history = fakeHistory({ fromList: true });
  closeWindow(history, productHref("A"));
  assert.deepEqual(history.asked, [["back"]]);
});

test("a window reached straight from its address is replaced by the list", () => {
  const history = fakeHistory({ __NA: true });
  closeWindow(history, "/category/?product=A");
  assert.deepEqual(history.asked, [["replace", null, "/category/"]]);
});

test("a late second close, when the list is already there, leaves nothing", () => {
  const history = fakeHistory({ fromList: true });
  closeWindow(history, "/category/");
  assert.deepEqual(history.asked, []);
});
