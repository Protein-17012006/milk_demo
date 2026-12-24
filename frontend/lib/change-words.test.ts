// The words of the windows that show changes (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { changeTitle, changeWords, gapTexts, kindsText, minutesText, productDays } from "./change-words.ts";

const at = "20261218-0635";
const low = { at, type: "LOW_STOCK", delta: -1, level_before: 3, level_after: 2 } as const;
const fell = { at, type: "DEPLETED", delta: -3, level_before: 9, level_after: 6 } as const;
const back = { at, type: "RESTOCKED", delta: 4, level_before: 0, level_after: 4, duration_min: 455 } as const;
const out = { at, type: "OOS", delta: -4, level_before: 4, level_after: 0 } as const;

test("minutes nobody has to work out", () => {
  assert.deepEqual([455, 35, 120, 0, 60].map(minutesText), ["7 h 35 min", "35 min", "2 h", "0 min", "1 h"]);
});

test("one change beside its numbers", () => {
  assert.deepEqual([low, out, fell].map((e) => changeWords(e)), ["Low", "Out of stock", "Fell by 3"]);
  assert.equal(changeWords(back), "Restocked after 7 h 35 min out of stock");
  assert.equal(changeWords({ ...back, duration_min: undefined }), "Restocked");
  assert.equal(changeWords({ ...back, duration_min: null }), "Restocked");
});

test("one change over its photos", () => {
  assert.equal(changeTitle(fell), "Fell from 9 to 6");
  assert.equal(changeTitle({ ...fell, level_before: undefined }), "Fell by 3"); // an older backend
  assert.equal(changeTitle(low), "Low");
});

test("a day of one product: each kind once, the worst first", () => {
  assert.equal(kindsText([low]), "Low");
  assert.equal(kindsText(Array(9).fill(low)), "Low 9 times"); // Slide Hot & Spicy, 17 Dec
  assert.equal(kindsText([low, back, low, back, low]), "Low 3 times, restocked twice"); // Slide Cheese, 17 Dec
  assert.equal(kindsText([back, fell, back, back]), "Count fell, restocked 3 times");
  assert.equal(kindsText([back, out]), "Out of stock, restocked");
});

test("a product the camera saw again is not called out of stock in its own history", () => {
  const again = { outAt: "2026-12-18T06:35:00+07:00", seenAt: "2026-12-18T16:35:28+07:00", lately: true };
  assert.equal(changeWords(out, again), "Counted 0");
  assert.equal(changeTitle(out, again), "Counted 0"); // over its photos too
  assert.equal(kindsText([out], false, again), "Counted 0");
  assert.equal(kindsText([out, back, { ...out, at: "20261218-0100" }], false, again), "Out of stock, counted 0, restocked");
});

test("a day that is not read to its end claims only what is known", () => {
  assert.equal(kindsText([low, low, low, back], true), "Low at least 3 times, restocked at least once");
});

test("the products of a day: what ran out, then what was low most often", () => {
  const e = (sku_id: string, type: "OOS" | "LOW_STOCK" | "RESTOCKED", store_id = "S1") => ({ sku_id, sku_name: sku_id, store_id, type });
  const days = productDays([e("Cheese", "RESTOCKED"), e("Original", "LOW_STOCK"), e("Cheese", "LOW_STOCK"), e("Hot", "LOW_STOCK"), e("Hot", "LOW_STOCK"), e("Milk", "OOS")]);
  assert.deepEqual(days.map((d) => d.items[0].sku_id), ["Milk", "Hot", "Cheese", "Original"]);
  assert.deepEqual(days[2].items.map((i) => i.type), ["RESTOCKED", "LOW_STOCK"]); // newest first, as they came
  assert.equal(productDays([e("Milk", "OOS"), e("Milk", "OOS", "S2")]).length, 2); // two shelves are not one
});

test("the stretch nobody measured is said once", () => {
  const gap = { after_gap: true, gap_from: "20261217-2050", gap_to: "20261218-0635" };
  assert.deepEqual(gapTexts([{}, gap, gap]), ["The shelf was not measured from 20:55, 17 Dec to 06:35."]);
  assert.deepEqual(gapTexts([{ after_gap: true, gap_from: "20261218-1200", gap_to: "20261218-1330" }]), ["The shelf was not measured from 12:05 to 13:30."]);
  assert.deepEqual(gapTexts([{ after_gap: true }]), []);
});
