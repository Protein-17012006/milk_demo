import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelPage, ApiModelPhoto, ApiPhotoMark } from "./api-types.ts";
import type { PhotoFilter } from "./model-page.ts";
import {
  answerKey, buildRows, expectedNumbers, footText, keptAnswers, matches, rowText, shortfallText, startAt, stepRow,
  unitsIn, windowTitle,
} from "./model-places.ts";

const NAMES = { hot: "Slide Hot & Spicy 160g", orig: "Slide Original 145g", th: "TH true MILK Sữa tươi 180ml" };

const mark = (x: number, result: ApiPhotoMark["result"], sku: string | null, place: string | null, group: string | null = null, said: string | null = null): ApiPhotoMark => ({
  x, y: 100, result, sku, said, group, place,
});

const photo = (id: string, day: string, time: string, marks: ApiPhotoMark[], over: Partial<ApiModelPhoto> = {}): ApiModelPhoto => ({
  id, day, taken_at: `${day}T${time}:00+07:00`, url: `u/${id}`, labelled_by: "agent", labelled_on: "2026-12-23", missed_marked: true,
  marks, not_judged: [], other_goods: [], ...over,
});

const D1 = "2026-12-17";
const D2 = "2026-12-18";

// place 17-0: hot, stands in the back, missed twice then on the lower shelf once (area and product are taken mark by mark)
// place 17-1: orig, called hot once and right twice
// place 18-0: th missed all day; place 18-1: a hidden one
const PHOTOS = [
  photo("a", D1, "06:45", [mark(10, "missed", "hot", "17-0", "back"), mark(50, "wrong_name", "orig", "17-1", "something_else", "hot")]),
  photo("b", D1, "07:45", [mark(10, "missed", "hot", "17-0", "back"), mark(50, "right", "orig", "17-1", null, "orig")]),
  photo("c", D1, "08:45", [mark(10, "missed", "orig", "17-0", "lower"), mark(50, "right", "orig", "17-1", null, "orig")]),
  photo("d", D2, "06:45", [mark(10, "missed", "th", "18-0", "all_day:th"), mark(90, "hidden", null, "18-1")]),
  // missed units not marked: nothing of it is counted
  photo("e", D2, "07:05", [mark(10, "right", "th", null), mark(50, "wrong_name", "orig", null, null, "hot")], { missed_marked: false }),
  photo("f", D2, "08:05", []),
];

const rows = (filter: PhotoFilter) => buildRows(PHOTOS, filter);
const count = (filter: PhotoFilter) => unitsIn(rows(filter));

test("a mark counts by its own group and product, never by the place's majority", () => {
  assert.equal(count({ group: "back" }), 2);
  assert.equal(count({ group: "lower" }), 1);
  assert.equal(count({ kind: "missed", sku: "hot" }), 2);
  assert.equal(count({ kind: "missed", sku: "orig" }), 1);
  assert.equal(count({ kind: "wrong_name", sku: "orig" }), 1);
  assert.equal(count({ kind: "lost" }), 5);
  assert.equal(count({ kind: "right" }), 2);
  assert.equal(count({ kind: "hidden" }), 1);
  assert.equal(count({ sku: "orig" }), 4);
  assert.equal(count({ group: "back", day: D2 }), 0);
});

test("a photo without the missed-units check adds nothing", () => {
  assert.equal(matches(PHOTOS[4].marks[1], PHOTOS[4], { kind: "wrong_name" }), false);
  assert.equal(count({ kind: "wrong_name" }), 1);
});

test("the total of the list is the number of matching marks, for every filter", () => {
  const all = PHOTOS.filter((p) => p.missed_marked).flatMap((p) => p.marks.map((m) => ({ m, p })));
  const filters: PhotoFilter[] = [];
  for (const kind of [undefined, "lost", "missed", "wrong_name", "right", "hidden"] as const)
    for (const sku of [undefined, "hot", "orig", "th"])
      for (const day of [undefined, D1, D2]) if (kind || sku) filters.push({ kind, sku, day });
  for (const group of ["back", "lower", "something_else", "all_day:th"]) for (const day of [undefined, D1, D2]) filters.push({ group, day });
  for (const filter of filters) assert.equal(count(filter), all.filter(({ m, p }) => matches(m, p, filter)).length, JSON.stringify(filter));
});

test("the places lost in most photos come first, then the older day", () => {
  assert.deepEqual(rows({ kind: "lost" }).map((r) => [r.key, r.count]), [["17-0", 3], ["17-1", 1], ["18-0", 1]]);
});

test("a row's strip is the day's counted photos, the unit's own mark on each", () => {
  const [hot] = rows({ group: "back" });
  assert.deepEqual(hot.shots.map((s) => [s.photo.id, s.mark?.result ?? "absent", s.matched]), [["a", "missed", true], ["b", "missed", true], ["c", "missed", false]]);
  const th = rows({ group: "all_day:th" })[0];
  assert.deepEqual(th.shots.map((s) => [s.photo.id, s.mark?.result ?? "absent"]), [["d", "missed"], ["f", "absent"]]);
});

test("with nothing but a day, every photo of it can be reached", () => {
  const list = rows({ day: D2 });
  assert.deepEqual(list.map((r) => [r.key, r.lone]), [["18-0", false], ["18-1", false], ["e", true], ["f", true]]);
});

test("a day's own view counts photos, not units", () => {
  assert.equal(rows({ day: D1 }).every((r) => !r.lone), true);
});

test("rows say who, how often and when", () => {
  const among = Object.keys(NAMES);
  const text = (filter: PhotoFilter, i = 0) => rowText(rows(filter)[i], filter, NAMES, among);
  assert.equal(text({ group: "back" }), "Hot & Spicy. Missed here in 2 of 3 photos, 17 Dec.");
  assert.equal(text({ kind: "missed" }), "Hot & Spicy and Original. Missed in all 3 photos, 17 Dec.");
  assert.equal(text({ kind: "wrong_name" }), "Really Original. Called Hot & Spicy in 1 of 3 photos, 17 Dec.");
  assert.equal(text({ kind: "right" }), "Original. Right in 2 of 3 photos, 17 Dec.");
  assert.equal(text({ kind: "hidden" }), "Too hidden to name. Missed in the 1 photo, 18 Dec.");
  assert.equal(text({ kind: "lost", sku: "th" }), "TH true MILK. Missed in the 1 photo, 18 Dec.");
  assert.equal(text({ day: D2 }, 2), "07:05, 18 Dec. Missed units were not marked in this photo.");
  assert.equal(text({ day: D2 }, 3), "08:05, 18 Dec. No marked units.");
});

test("the start is the place that holds the very mark that was pressed", () => {
  const list = rows({ kind: "lost" });
  assert.deepEqual(startAt(list, { photo: "b", x: 10, y: 100 }), { row: 0, shot: 1 });
  assert.deepEqual(startAt(list, { photo: "a", x: 50, y: 100 }), { row: 1, shot: 0 });
  assert.deepEqual(startAt(list, { photo: "zz", x: 0, y: 0 }), { row: 0, shot: 0 });
  assert.deepEqual(startAt(list), { row: 0, shot: 0 });
});

test("arrows go round the list", () => {
  assert.equal(stepRow(0, -1, 3), 2);
  assert.equal(stepRow(2, 1, 3), 0);
  assert.equal(stepRow(0, 1, 0), 0);
});

const PAGE = {
  live_version: "r1",
  version_before: { version: "v3", right: 5, missed: 387, wrong_name: 35, too_hidden_to_name: 2 },
  score: { right: 1456, missed: 315, wrong_name: 48, too_hidden_to_name: 158 },
  groups: [{ key: "back", sku: null, lost: 147, places: 34, by_day: { [D1]: [12, 80] } }],
  products: [{ sku: "hot", of: 40, right: 30, missed: 7, called: { orig: 2, th: 1 } }],
  days: [
    { day: D2, version: "r1", right: 117, missed: 56, wrong_name: 5, too_hidden_to_name: 9, photos: 11, by_product: { hot: { of: 20, right: 12, missed: 6, wrong_name: 2 } } },
    { day: D1, version: "v3", right: null, missed: null, wrong_name: null, too_hidden_to_name: null, photos: 6, by_product: {} },
  ],
} as unknown as ApiModelPage;

test("the number of a button is the page's own", () => {
  const units = (filter: PhotoFilter, version = "r1") => expectedNumbers(filter, version, PAGE).units;
  assert.equal(units({ group: "back" }), 147);
  assert.equal(expectedNumbers({ group: "back" }, "r1", PAGE).places, 34);
  assert.equal(units({ group: "back", day: D1 }), 12);
  assert.equal(units({ group: "back", day: D2 }), 0);
  assert.equal(units({ kind: "missed" }), 315);
  assert.equal(units({ kind: "lost" }), 363);
  assert.equal(units({ kind: "hidden" }), 158);
  assert.equal(units({ kind: "wrong_name", version: "v3" }, "v3"), 35);
  assert.equal(units({ kind: "missed", sku: "hot" }), 7);
  assert.equal(units({ kind: "lost", sku: "hot" }), 10);
  assert.equal(units({ sku: "hot" }), 40);
  assert.equal(units({ kind: "missed", day: D2 }), 56);
  assert.equal(units({ kind: "wrong_name", day: D2, sku: "hot" }), 2);
  assert.equal(units({ kind: "missed", day: D2, sku: "th" }), 0);
});

test("a number the page does not know stays unknown, and a day without anything else is counted in photos", () => {
  assert.equal(expectedNumbers({ kind: "missed", day: D1, version: "v3" }, "v3", PAGE).units, null);
  assert.equal(expectedNumbers({ kind: "missed", sku: "hot", version: "v3" }, "v3", PAGE).units, null);
  assert.deepEqual(expectedNumbers({ day: D2 }, "r1", PAGE), { units: null, places: null, photos: 11 });
});

test("the title carries the button's number", () => {
  const among = Object.keys(NAMES);
  const title = (filter: PhotoFilter, shown: { units: number; places: number; photos: number }, expected = { units: null as number | null, places: null as number | null, photos: null as number | null }) =>
    windowTitle(filter, shown, expected, NAMES, among);
  const shown = { units: 38, places: 9, photos: 12 };
  assert.equal(title({ group: "back" }, shown, { units: 50, places: 34, photos: null }), "Back row, missed: 50 units at 34 places");
  assert.equal(title({ group: "something_else" }, shown), "Called something else: 38 units at 9 places");
  assert.equal(title({ group: "all_day:th", day: D2 }, { units: 1, places: 1, photos: 1 }), "TH true MILK, missed, 18 Dec: 1 unit at 1 place");
  // the places the page has no number for are left out when some photos are missing
  assert.equal(title({ kind: "missed", day: D2 }, shown, { units: 56, places: null, photos: null }), "Missed, 18 Dec: 56 units");
  assert.equal(title({ kind: "wrong_name", sku: "orig" }, shown, { units: 38, places: null, photos: null }), "Original, called something else: 38 units at 9 places");
  assert.equal(title({ sku: "hot" }, shown), "Hot & Spicy: 38 units at 9 places");
  assert.equal(title({ kind: "lost" }, shown), "Missed or called something else: 38 units at 9 places");
  assert.equal(title({ day: D2 }, shown, { units: null, places: null, photos: 11 }), "18 Dec: 11 photos");
  assert.equal(title({}, shown), "12 labelled photos");
});

test("photos that are held back are said as a count, never why", () => {
  assert.equal(shortfallText(38, 50), "Photos for 38 of these 50.");
  assert.equal(shortfallText(0, 1234), "Photos for 0 of these 1,234.");
  assert.equal(shortfallText(50, 50), null);
  assert.equal(shortfallText(38, null), null);
});

test("the foot says when the photo was taken and who labelled it", () => {
  assert.equal(footText(PHOTOS[0]), "06:45, 17 Dec. Labelled by an AI agent on 23 Dec, not rechecked.");
  assert.equal(footText({ ...PHOTOS[0], labelled_by: "person", labelled_on: "2026-12-17" }), "06:45, 17 Dec. Labelled by a person.");
  assert.equal(footText({ ...PHOTOS[0], labelled_on: null }), "06:45, 17 Dec. Labelled by an AI agent, not rechecked.");
});

test("an answer is kept for reopening, until its photo links grow old or the page's numbers move", () => {
  let now = 0;
  const kept = keptAnswers<number>(1000, () => now);
  kept.put("a", 1);
  now = 999;
  assert.equal(kept.get("a"), 1);
  now = 1000;
  assert.equal(kept.get("a"), undefined);
  kept.put("a", 2);
  kept.drop("a");
  assert.equal(kept.get("a"), undefined);
  const page = answersPage();
  assert.notEqual(answerKey({ version: "r1", from: D1 }, page), answerKey({ version: "r1", from: D2 }, page));
});

const answersPage = () => ({
  live_version: "r1",
  score: { right: 8, missed: 1, wrong_name: 1, too_hidden_to_name: 0, photos: 4 },
  version_before: { version: "v3", right: 5, missed: 4, wrong_name: 1, too_hidden_to_name: 0, photos: 3 },
  groups: [{ key: "back", lost: 1, places: 1 }],
  days: [
    { day: D2, version: "r1", right: 4, missed: 1, wrong_name: 0, too_hidden_to_name: 0, photos: 2, photos_not_marked: 0, by_product: { hot: { of: 5, right: 4, missed: 1, wrong_name: 0 } } },
    { day: D1, version: "r1", right: 4, missed: 0, wrong_name: 1, too_hidden_to_name: 0, photos: 2, photos_not_marked: 0, by_product: {} },
    { day: D1, version: "v3", right: 5, missed: 4, wrong_name: 1, too_hidden_to_name: 0, photos: 3, photos_not_marked: 0, by_product: {} },
  ],
}) as never as Parameters<typeof answerKey>[1];

test("photos are read anew when any number they make up has moved, and only then", () => {
  const all = { version: "r1", from: D1, to: D2 }, before = answerKey(all, answersPage());
  assert.equal(answerKey(all, answersPage()), before);
  const moved = (change: (page: ReturnType<typeof answersPage>) => void) => { const page = answersPage(); change(page); return page; };
  // one unit is given another name: none of the sums moves
  assert.notEqual(answerKey(all, moved((p) => { p.days[0].by_product = { orig: p.days[0].by_product.hot }; })), before);
  // a right one is now called something else: as many units as before
  assert.notEqual(answerKey(all, moved((p) => { p.days[1].right = 3; p.days[1].wrong_name = 2; })), before);
  // a photo without marks on a day that has a score
  assert.notEqual(answerKey(all, moved((p) => { p.days[0].photos = 3; p.days[0].photos_not_marked = 1; })), before);
  // another version's day, a day that was not asked for, and the units of the last photo are not these photos' business
  assert.equal(answerKey(all, moved((p) => { p.days[2].right = 6; })), before);
  assert.equal(answerKey({ ...all, from: D2 }, moved((p) => { p.days[1].photos = 9; })), answerKey({ ...all, from: D2 }, answersPage()));
  assert.equal(answerKey(all, moved((p) => { p.days[0].last_units = 7; p.days[0].units_by_hour = { "9": 7 }; })), before);
});

test("right counts only the right marks, and the photos where nobody could name it are said", () => {
  const five = ["06:00", "07:00", "08:00", "09:00", "10:00"].map((t, i) =>
    photo(`h${i}`, D1, t, [mark(10, i < 2 ? "right" : "hidden", i < 2 ? "orig" : null, "p")]));
  const [row] = buildRows(five, { day: D1 });
  assert.equal(rowText(row, { day: D1 }, NAMES, []), "Original. Right in 2 of 5 photos, too hidden to name in 3, 17 Dec.");
  const missed = five.map((p, i) => ({ ...p, marks: [mark(10, i < 2 ? "missed" : "hidden", i < 2 ? "orig" : null, "p")] }));
  const [lost] = buildRows(missed, { day: D1 });
  assert.equal(rowText(lost, { day: D1 }, NAMES, []), "Original. Missed in 2 of 5 photos, too hidden to name in 3, 17 Dec.");
});

test("fewer places in the list than the page says are said too", () => {
  assert.equal(shortfallText(10, 18, { shown: 4, expected: 6 }), "Photos for 10 of these 18 units, at 4 of 6 places.");
  assert.equal(shortfallText(10, 18, { shown: 6, expected: 6 }), "Photos for 10 of these 18.");
  assert.equal(shortfallText(10, 18, { shown: 4, expected: null }), "Photos for 10 of these 18.");
});
