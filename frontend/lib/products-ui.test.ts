// Unit tests for lib/products-ui.ts (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";

import { showStoreFilter } from "./products-ui.ts";

test("a Store filter is offered only when there is more than one store", () => {
  assert.equal(showStoreFilter(0), false);
  assert.equal(showStoreFilter(1), false);
  assert.equal(showStoreFilter(2), true);
});
