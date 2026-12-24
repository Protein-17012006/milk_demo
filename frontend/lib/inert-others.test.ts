import assert from "node:assert/strict";
import { test } from "node:test";
import { inertOthers } from "./inert-others.ts";

const part = (inert = false) => ({ inert });

test("every part beside the one kept goes inert, and comes back as it was", () => {
  const [menu, page, kept, asleep] = [part(), part(), part(), part(true)];
  const back = inertOthers([menu, page, kept, asleep], kept);
  assert.deepEqual([menu.inert, page.inert, kept.inert, asleep.inert], [true, true, false, true]);
  back();
  assert.deepEqual([menu.inert, page.inert, kept.inert, asleep.inert], [false, false, false, true]);
});
