// Unit tests for what the Model page still uses of labelling (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import { CURRENT_LABEL_RULE, FLAVOUR_KEYS, relabelQueue } from "./audit-labeling.ts";
import type { RelabelCandidate } from "./audit-labeling.ts";

test("Relabel them opens the done scoring frames labelled before rule B, oldest first", () => {
  const frame = (audit_id: string, capture_timestamp: string, fields: Partial<RelabelCandidate> = {}) =>
    ({ audit_id, capture_timestamp, purpose: "scoring", status: "done", label_rule: null, ...fields }) as RelabelCandidate;
  assert.deepEqual(
    relabelQueue([
      frame("AUD-20261124-12", "2026-11-24T12:05:00+07:00"),
      frame("AUD-20261123-17", "2026-11-23T17:44:38+07:00"),
      frame("AUD-20261123-18", "2026-11-23T18:49:00+07:00", { label_rule: CURRENT_LABEL_RULE }), // already under the current rule
      frame("AUD-20261123-19", "2026-11-23T19:13:00+07:00", { label_rule: "A" }), // rule A left out the milk
      frame("TRN-20261123-09", "2026-11-23T09:00:00+07:00", { purpose: "training" }), // never scored
      frame("AUD-20261123-08", "2026-11-23T08:00:00+07:00", { status: "pending" }), // not labelled yet
    ]),
    ["AUD-20261123-17", "AUD-20261123-19", "AUD-20261124-12"]
  );
  assert.deepEqual(relabelQueue([]), []);
});

test("ten keys pick a flavour, the n-th key the n-th look-alike", () => {
  assert.equal(FLAVOUR_KEYS.length, 10);
  assert.equal(FLAVOUR_KEYS[0], "q");
  assert.equal(FLAVOUR_KEYS[9], "p");
});
