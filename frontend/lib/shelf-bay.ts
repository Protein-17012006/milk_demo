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

/** Up to this many products every row is on show. */
const WHOLE = 12;
/** Of a long plan with nothing short, so many rows still stand on the shelf. */
const FEW = 5;

interface Standing {
  status: string;
}

/** The rows of the drawn shelf: what needs a look first, then what is in stock under one word. Of a long plan the second
 * part waits behind a button; hidden: how many rows it brings. */
export function shelfGroups<T extends Standing>(plan: T[], all: boolean): { groups: { heading?: string; rows: T[] }[]; long: boolean; hidden: number } {
  const look = plan.filter((r) => r.status !== "IN_STOCK");
  const stocked = plan.filter((r) => r.status === "IN_STOCK");
  const first = look.length > 0 ? 0 : FEW;
  const long = plan.length > WHOLE && stocked.length > first;
  const shown = long && !all ? stocked.slice(0, first) : stocked;
  return {
    groups: [{ rows: look }, { heading: "In stock", rows: shown }].filter((g) => g.rows.length > 0),
    long,
    hidden: stocked.length - shown.length,
  };
}
