// Unit tests for the picture of one unit (run: npm test).
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { PICTURES, unitPicture } from "./unit-picture.ts";

const FOLDER = join(import.meta.dirname, "..", "public", "images", "units");

/** Width and height of a WebP file, from its first chunk. */
function sizeOf(file: Buffer): [number, number] {
  const kind = file.toString("latin1", 12, 16);
  if (kind === "VP8X") return [1 + file.readUIntLE(24, 3), 1 + file.readUIntLE(27, 3)];
  if (kind === "VP8L") return [1 + (file.readUInt32LE(21) & 0x3fff), 1 + ((file.readUInt32LE(21) >> 14) & 0x3fff)];
  return [file.readUInt16LE(26) & 0x3fff, file.readUInt16LE(28) & 0x3fff];
}

test("a product stands on the shelf as one unit of itself, a can taller than a carton", () => {
  const can = unitPicture({ image_url: "/images/products/slide-original-145g.png", pack_type: "Can" });
  const carton = unitPicture({ image_url: "/images/products/vinamilk-100-fresh-milk-sweetened-180ml.png", pack_type: "Box" });
  assert.equal(can.src, "/images/units/slide-original-145g.webp");
  assert.equal(carton.src, "/images/units/vinamilk-100-fresh-milk-sweetened-180ml.webp");
  assert.equal(can.tall, 230);
  assert.equal(carton.tall, 124);
  assert.ok(can.ratio > 0.29 && can.ratio < 0.34);
  assert.ok(Math.abs(carton.ratio - 49 / 124) < 0.005);
});

test("a product without a picture is a plain pack of its kind, never the picture of another", () => {
  for (const image_url of [null, undefined, "", "/images/products/slide-barbecue-150g.png", "https://cdn.example.com/slide-original-145g.png", "/images/products/constructor.png"]) {
    assert.deepEqual(unitPicture({ image_url, pack_type: "Can" }), { src: null, tall: 230, ratio: 75 / 230 }, String(image_url));
    assert.deepEqual(unitPicture({ image_url, pack_type: "Box" }), { src: null, tall: 124, ratio: 49 / 124 }, String(image_url));
    assert.deepEqual(unitPicture({ image_url }), { src: null, tall: 124, ratio: 49 / 124 }, String(image_url));
  }
});

test("the pictures that ship with the site are the ones the list knows, at their true size, under 200 KB together", () => {
  const files = readdirSync(FOLDER);
  assert.deepEqual(files.toSorted(), Object.keys(PICTURES).map((stem) => `${stem}.webp`).toSorted());
  let bytes = 0;
  for (const name of files) {
    const file = readFileSync(join(FOLDER, name));
    bytes += file.length;
    assert.deepEqual(sizeOf(file), [...PICTURES[name.replace(/\.webp$/, "")]].slice(0, 2), name);
  }
  assert.ok(bytes < 200 * 1024, `${bytes} bytes`);
});
