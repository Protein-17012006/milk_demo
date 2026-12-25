import assert from "node:assert/strict";
import { test } from "node:test";
import { storesStamp } from "./model-status.ts";

test("an open page reads the stores again every five minutes, so the age of the last photo stays true", () => {
  const at = (time: string) => storesStamp(0, new Date(`2026-12-18T${time}+07:00`));
  assert.equal(at("13:35:00"), at("13:39:59"));
  assert.notEqual(at("13:39:59"), at("13:40:00"));
  assert.notEqual(storesStamp(1, new Date(0)), storesStamp(0, new Date(0))); // a save in the labeller
});
