// One product's place on the drawn shelf: how many units stand on the line, and which names stand for two products
// that are counted as one. The drawing is a chart of the count, not of where things stand in the shop.

/** The most units a bay has room for. */
export const BAY_UNITS = 8;

/** Up to 8 units are drawn one by one; from 9 on, 7 of them and "+n" for the others. */
export function standing(units: number): { drawn: number; more: number } {
  const n = Math.max(0, Math.floor(units) || 0);
  return n > BAY_UNITS ? { drawn: BAY_UNITS - 1, more: n - (BAY_UNITS - 1) } : { drawn: n, more: 0 };
}

/** Up to this many units the bays are narrow; one product with more makes all of them wide. */
const NARROW_UNITS = 5;
export const bayWidth = (units: number[]): "narrow" | "wide" => (units.every((n) => n <= NARROW_UNITS) ? "narrow" : "wide");

/** A name such as "Milk 180ml (Sweetened + Low sugar)": the camera counts the kinds in the brackets as one product. */
export const countsTwoKinds = (name: string): boolean => /\([^()]*\S\s*\+\s*\S[^()]*\)/.test(name);

export const TWO_KINDS = "Both kinds are counted together";

/** Up to this many products stand at full size; a longer plan is drawn smaller, all of it at one scale. */
const ROOMY = 8;
export const shelfSize = (products: number): "roomy" | "close" => (products <= ROOMY ? "roomy" : "close");
