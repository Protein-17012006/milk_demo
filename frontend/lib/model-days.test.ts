import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiModelDay, ApiModelDisplay } from "./api-types";
import {
  DAY_ROWS, barCell, dayList, labelledText, noPhotosRow, productRows, readingsText, rowKey, sizeNote, stoodOutText, unitsCell,
} from "./model-days.ts";

const day = (over: Partial<ApiModelDay> = {}): ApiModelDay => ({
  day: "2026-12-18", today: false, version: "v2", units_by_hour: { "6": 4, "7": 5 }, units_middle_hour: 4.5,
  readings: 20, shelf_in_view: 18, state: "scored", right: 120, missed: 25, wrong_name: 5, of: 150,
  per_100: [80, 16.7, 3.3], of_100: [80, 17, 3], photos_with_goods: 12, too_hidden_to_name: 0, labelled_by: { agent: 12 },
  by_product: {}, photos: 12, photos_not_marked: 0, stood_out: [], ...over,
});

const camera = (over: Partial<ApiModelDisplay> = {}): ApiModelDisplay => ({
  camera_id: "C", store_id: "S", visible: true, since: null, last_visible_at: "2026-12-18T16:40:00+07:00",
  updated_at: "2026-12-18T16:50:00+07:00", open_time: "06:00", close_time: "22:00", ...over,
});

const days = (n: number, version = "v2") =>
  Array.from({ length: n }, (_, i) => day({ day: `2026-12-${String(28 - i).padStart(2, "0")}`, version }));

test("nine newest rows, the rest behind Earlier days", () => {
  assert.equal(DAY_ROWS, 9);
  const rows = (all: boolean) => dayList(days(12), all).filter((item) => item.kind === "day").length;
  assert.equal(rows(false), 9);
  assert.equal(rows(true), 12);
});

test("a line where the list goes over to an older version; a day with two versions is two rows", () => {
  const two = [
    day({ day: "2026-12-11" }),
    day({ day: "2026-12-10", stood_out: [{ kind: "new_version", at: "2026-12-10T11:40:00+07:00" }] }),
    day({ day: "2026-12-10", version: "v1" }),
  ];
  const items = dayList(two, false);
  assert.deepEqual(items.map((i) => i.kind), ["day", "day", "split", "day"]);
  assert.equal(items[2].kind === "split" && items[2].text, "New version live from 11:40, 10 Dec");
  // the line says it, so the row above does not say it again
  assert.equal(items[1].kind === "day" && items[1].saidByLine, true);
  assert.equal(items[0].kind === "day" && items[0].saidByLine, false);
  assert.notEqual(rowKey(two[1]), rowKey(two[2]));
});

test("an older switch without a time is dated by the first day of the newer version", () => {
  const items = dayList([day({ day: "2026-12-05", version: "v1" }), day({ day: "2026-12-04", version: "v0" })], false);
  assert.equal(items[1].kind === "split" && items[1].text, "New version live from 5 Dec");
});

test("the camera off: one line from the day after the last photo, not counted back from today", () => {
  const now = "2026-12-25T12:00:00+07:00";
  assert.deepEqual(noPhotosRow(camera(), now), { label: "19 Dec on", text: "No photos since 16:50, 18 Dec" });
  assert.equal(noPhotosRow(camera(), "2026-12-18T23:00:00+07:00"), null);
  // before opening the next morning nothing is missing yet
  assert.equal(noPhotosRow(camera({ updated_at: "2026-12-18T22:00:00+07:00" }), "2026-12-19T06:10:00+07:00"), null);
  assert.equal(noPhotosRow(null, now), null);
});

test("a past day gives its middle hour, unknown stays unknown", () => {
  assert.deepEqual(unitsCell(day(), camera(), "2026-12-25T12:00:00+07:00"), { n: 5, unit: "units", after: "" });
  assert.deepEqual(unitsCell(day({ units_middle_hour: 1 }), camera(), "2026-12-25T12:00:00+07:00"), { n: 1, unit: "unit", after: "" });
  assert.equal(unitsCell(day({ units_middle_hour: null }), camera(), "2026-12-25T12:00:00+07:00"), null);
});

test("today: now only while the last reading is the latest one of an open shop", () => {
  const today = day({ today: true, last_units: 2, last_units_at: "11:55" });
  const fresh = camera({ last_visible_at: "2026-12-18T12:00:10+07:00", updated_at: "2026-12-18T12:00:25+07:00" });
  assert.deepEqual(unitsCell(today, fresh, "2026-12-18T12:02:00+07:00"), { n: 2, unit: "units", after: "now" });
  // later newer photos do not show the shelf
  const blind = { ...fresh, updated_at: "2026-12-18T12:10:00+07:00" };
  assert.equal(unitsCell(today, blind, "2026-12-18T12:11:00+07:00")?.after, "at 11:55");
  // no photo for a while
  assert.equal(unitsCell(today, fresh, "2026-12-18T13:00:00+07:00")?.after, "at 11:55");
  // the shop is closed: never "now", and never "0 now"
  const night = camera({ last_visible_at: "2026-12-18T21:00:10+07:00", updated_at: "2026-12-18T21:00:25+07:00", close_time: "21:00" });
  const closed = day({ today: true, last_units: 18, last_units_at: "21:00" });
  assert.deepEqual(unitsCell(closed, night, "2026-12-18T21:05:00+07:00"), { n: 18, unit: "units", after: "at 21:00" });
  assert.equal(unitsCell(day({ today: true, last_units: null, last_units_at: null }), fresh, "2026-12-18T12:02:00+07:00"), null);
});

test("the bar cell: a bar, a plain count for a small sample, or why there is no score", () => {
  assert.deepEqual(barCell(day()), { kind: "bar", parts: [80, 17, 3], pale: false });
  assert.deepEqual(barCell(day({ of: 60 })), { kind: "bar", parts: [80, 17, 3], pale: true });
  assert.deepEqual(barCell(day({ photos_with_goods: 5 })), { kind: "bar", parts: [80, 17, 3], pale: true });
  assert.deepEqual(barCell(day({ of: 20, right: 18 })), { kind: "count", text: "18 of 20" });
  const none = (state: ApiModelDay["state"]) => barCell(day({ state, of: null, of_100: null, right: null }));
  assert.deepEqual(none("not_labelled"), { kind: "none", text: "not labelled yet" });
  assert.deepEqual(none("not_marked"), { kind: "none", text: "missed units were not marked" });
  assert.deepEqual(none("no_goods"), { kind: "none", text: "no goods in the labelled photos" });
});

test("a small sample says its size", () => {
  assert.equal(sizeNote(day()), null);
  assert.equal(sizeNote(day({ of: 102, photos_with_goods: 5 })), "102 units, 5 photos.");
  assert.equal(sizeNote(day({ of: 20 })), null); // the count already says it
  assert.equal(sizeNote(day({ state: "not_labelled", of: null })), null);
});

const NAMES = {
  choc: "Slide Choc 145g",
  milk: "Moo Milk Sữa Tươi Tiệt Trùng 180ml (Có đường + Ít đường)",
};

test("what stood out: the four kinds in words from the data", () => {
  const say = (...stood: ApiModelDay["stood_out"]) => stoodOutText(day({ stood_out: stood }), NAMES, ["choc", "milk"]);
  assert.deepEqual(say({ kind: "new_version", at: "2026-12-10T11:40:00+07:00" }), ["New version live from 11:40."]);
  assert.deepEqual(say({ kind: "new_version", at: null }), ["New version live."]);
  assert.deepEqual(say({ kind: "product_gone", sku: "choc", today: [2, 122], yesterday: [136, 171] }), [
    "Slide Choc 145g: seen in 2 of 122 checks, 136 of 171 the day before.",
  ]);
  assert.deepEqual(say({ kind: "fell", at: "07:00", from: 11.2, to: 1.85, back: null, on_the_shelf: null }), [
    "Units per photo fell from 11 to 2 at 07:00.",
  ]);
  assert.deepEqual(say({ kind: "fell", at: "07:00", from: 10, to: 5, back: "09:00", on_the_shelf: [13, 6] }), [
    "Units per photo fell from 10 to 5 at 07:00, back at 09:00. Labels: the shelf had less.",
  ]);
  assert.deepEqual(say({ kind: "fell", at: "17:00", from: 7, to: 1, back: null, on_the_shelf: [12, 11.5] }), [
    "Units per photo fell from 7 to 1 at 17:00. Labels: 12 units on the shelf before, 11.5 after.",
  ]);
  assert.deepEqual(say({ kind: "product_pulls", sku: "choc", without: 73.1 }), ["Without Slide Choc 145g the day is 73 right."]);
});

test("a product that went and pulls the day is one sentence; a long name is written short", () => {
  const stood: ApiModelDay["stood_out"] = [
    { kind: "product_gone", sku: "milk", today: [2, 122], yesterday: [136, 171] },
    { kind: "product_pulls", sku: "milk", without: 82.4 },
  ];
  assert.deepEqual(stoodOutText(day({ stood_out: stood }), NAMES, ["choc", "milk"]), [
    "Moo Milk: seen in 2 of 122 checks, 136 of 171 the day before. Without it the day is 82 right.",
  ]);
});

test("an opened day: products with most missed first", () => {
  const by_product = { a: { of: 9, right: 9, missed: 0, wrong_name: 0 }, b: { of: 5, right: 2, missed: 3, wrong_name: 0 }, c: { of: 20, right: 20, missed: 0, wrong_name: 0 } };
  assert.deepEqual(productRows(day({ by_product })).map((r) => r.sku), ["b", "c", "a"]);
});

test("an opened day: the readings and who labelled", () => {
  assert.equal(readingsText(day()), "18 of 20 readings saw the shelf");
  assert.equal(readingsText(day({ readings: 0, shelf_in_view: 0 })), "How many readings saw the shelf is not known.");
  assert.deepEqual(labelledText(day()), ["12 photos labelled by an AI agent."]);
  assert.deepEqual(labelledText(day({ labelled_by: { agent: 9 }, photos: 11, photos_with_goods: 9, photos_not_marked: 2 })), [
    "9 photos labelled by an AI agent.", "Missed units were not marked in 2 more photos.",
  ]);
  assert.deepEqual(labelledText(day({ labelled_by: { agent: 6, person: 7 }, photos: 15, photos_with_goods: 13 })), [
    "6 photos with goods labelled by an AI agent, 7 by a person.", "2 more photos have no goods.",
  ]);
  assert.deepEqual(labelledText(day({ labelled_by: { person: 1 }, photos: 1 })), ["1 photo labelled by a person."]);
  assert.deepEqual(labelledText(day({ state: "not_marked", labelled_by: {}, photos: 6, photos_not_marked: 6 })), [
    "Missed units were not marked in these 6 photos.",
  ]);
  assert.deepEqual(labelledText(day({ state: "not_marked", labelled_by: {}, photos: 1, photos_not_marked: 1 })), [
    "Missed units were not marked in this photo.",
  ]);
  assert.deepEqual(labelledText(day({ state: "no_goods", labelled_by: {}, photos: 3 })), ["No goods in these 3 photos."]);
  assert.deepEqual(labelledText(day({ state: "not_labelled", labelled_by: {}, photos: 0 })), ["No photo of this day is labelled yet."]);
});

test("today's row of the older version has no last reading of its own: its middle hour stands", () => {
  assert.deepEqual(unitsCell(day({ today: true }), camera(), "2026-12-18T12:00:00+07:00"), { n: 5, unit: "units", after: "" });
  assert.equal(unitsCell(day({ today: true, last_units: null, last_units_at: null }), camera(), "2026-12-18T12:00:00+07:00"), null);
});
