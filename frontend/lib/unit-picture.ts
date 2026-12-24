// One unit of a product, to stand on a drawn shelf: its picture on a clear ground, or a plain pack where there is none.
// All units are drawn at one scale, so a can stands taller than a carton, as in the shop. The pictures ship with the site
// in public/images/units, under the name of the product's photo (image_url of the SKU master). A product without one is a
// plain pack with its own name beside it, never the picture of another product.

/** The pictures in public/images/units: width and height in pixels, and how tall the real unit is, in millimetres. */
export const PICTURES: Record<string, readonly [width: number, height: number, tall: number]> = {
  "slide-cheese-145g": [50, 158, 230],
  "slide-hot-spicy-160g": [48, 158, 230],
  "slide-original-145g": [49, 156, 230],
  "slide-sour-cream-onion-150g": [48, 158, 230],
  "th-true-milk-fresh-milk-180ml": [98, 248, 124],
  "th-true-milk-fresh-milk-low-sugar-180ml": [98, 248, 124],
  "th-true-milk-fresh-milk-sweetened-180ml": [98, 248, 124],
  "vinamilk-100-fresh-milk-low-sugar-180ml": [98, 248, 124],
  "vinamilk-100-fresh-milk-sweetened-180ml": [98, 248, 124],
  "vinamilk-100-fresh-milk-unsweetened-180ml": [98, 248, 124],
  "vinamilk-100-low-fat-banana-milk-180ml": [98, 248, 124],
  "vinamilk-100-skimmed-chocolate-milk-180ml": [98, 248, 124],
  "vinamilk-100-skimmed-melon-milk-180ml": [98, 248, 124],
  "vinamilk-9-nuts-milk-low-sugar-180ml": [98, 248, 124],
  "vinamilk-almond-soy-milk-low-sugar-180ml": [98, 248, 124],
  "vinamilk-black-sesame-soy-milk-low-sugar-180ml": [98, 248, 124],
  "vinamilk-high-calcium-soy-milk-low-sugar-180ml": [98, 248, 124],
};

const CAN = { tall: 230, ratio: 75 / 230 };
const CARTON = { tall: 124, ratio: 49 / 124 };

export interface UnitPicture {
  /** null: there is no picture, draw a plain pack. */
  src: string | null;
  /** How tall the unit stands, in millimetres. */
  tall: number;
  /** Width over height of what is drawn: set the height, the width follows. */
  ratio: number;
}

export function unitPicture(product: { image_url?: string | null; pack_type?: string | null }): UnitPicture {
  const stem = /^\/images\/products\/([\w-]+)\.png$/.exec(product.image_url?.trim() ?? "")?.[1];
  const picture = stem && Object.hasOwn(PICTURES, stem) ? PICTURES[stem] : null;
  if (picture) return { src: `/images/units/${stem}.webp`, tall: picture[2], ratio: picture[0] / picture[1] };
  return { src: null, ...(product.pack_type === "Can" ? CAN : CARTON) };
}
