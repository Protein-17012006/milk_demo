// Unit tests for the Products review queue summary (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import { reviewSummary } from "./review-queue.ts";

const item = (status: string, flag_reason: string) => ({ status, flag_reason });

test("only readings nobody has confirmed or corrected are waiting, counted by reason", () => {
  const summary = reviewSummary([
    item("Chờ duyệt", "Low Confidence"),
    item("Chờ duyệt", "Unrecognized"),
    item("Chờ duyệt", "Low Confidence"),
    item("Đã xác nhận", "Low Confidence"),
    item("Đã sửa", "Unrecognized"),
  ]);
  assert.deepEqual(summary, { waiting: 3, waitingLowConfidence: 2, waitingUnrecognized: 1, checked: 2 });
});

test("an empty queue has nothing waiting", () => {
  assert.deepEqual(reviewSummary([]), { waiting: 0, waitingLowConfidence: 0, waitingUnrecognized: 0, checked: 0 });
});

test("a status the page does not know is still waiting, never counted as checked", () => {
  assert.deepEqual(reviewSummary([item("", "Low Confidence")]), {
    waiting: 1,
    waitingLowConfidence: 1,
    waitingUnrecognized: 0,
    checked: 0,
  });
});
