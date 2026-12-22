// The walk through the alerts to confirm (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent } from "./api-types";
import { answeredCount, joinQueue, latestVerdict, mergeAlerts, withAnswers } from "./alert-walk.ts";

const alert = (event_key: string, verdict?: ApiShelfEvent["verdict"]) => ({ store_id: "S1", event_key, verdict });
const keys = (items: { event_key: string }[]) => items.map((i) => i.event_key);

test("the pages of alerts read so far, an alert once", () => {
  assert.deepEqual(keys(mergeAlerts([alert("3"), alert("2")], [[alert("2"), alert("1")]])), ["3", "2", "1"]);
});

test("the answers given here stand on top of the list's", () => {
  const items = withAnswers([alert("2"), alert("1", "wrong")], { "S1|2": "right" });
  assert.deepEqual(items.map((i) => i.verdict), ["right", "wrong"]);
});

test("answers that count towards the share: right and wrong, not unsure", () => {
  assert.equal(answeredCount([alert("1", "right"), alert("2", "wrong"), alert("3", "unsure"), alert("4")]), 2);
});

test("an alert that appears during the walk joins its end", () => {
  const queue = [alert("2"), alert("1")];
  assert.equal(joinQueue(queue, [alert("1")]), null); // nothing new
  const grown = joinQueue(queue, [alert("3"), alert("1")]);
  assert.deepEqual(keys(grown ?? []), ["2", "1", "3"]);
  assert.equal(grown?.[0], queue[0]); // the one on show stays the same object
});

test("the open alert shows what a teammate has answered since the walk began", () => {
  const open = alert("1");
  assert.equal(latestVerdict(open, {}, [alert("1", "wrong")]), "wrong");
  assert.equal(latestVerdict(open, { "S1|1": "right" }, [alert("1", "wrong")]), "right");
  assert.equal(latestVerdict(alert("9", "unsure"), {}, []), "unsure"); // opened from the changes, not an alert waiting
});
