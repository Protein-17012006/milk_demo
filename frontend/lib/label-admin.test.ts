import { test } from "node:test";
import assert from "node:assert/strict";
import { oldRuleText } from "./label-admin.ts";

test("says how many frames wait for the current rule, nothing with none or unknown", () => {
  assert.equal(oldRuleText(1), "1 frame was labelled before rule B.");
  assert.equal(oldRuleText(1234), "1,234 frames were labelled before rule B.");
  assert.equal(oldRuleText(0), null);
  assert.equal(oldRuleText(undefined), null);
});
