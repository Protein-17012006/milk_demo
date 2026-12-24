// The rows of the shelf's list on the Dashboard, and which names stand for two products that are counted as one.

/** Up to this many products every row is on show. */
const WHOLE = 12;
/** Of a long plan with nothing short, so many rows are still on show. */
const FEW = 5;

/** What needs a look first, then what is in stock. Of a long plan the second part waits behind a button; hidden: how many
 * rows it brings. */
export function shownRows<T extends { status: string }>(plan: T[], all: boolean): { rows: T[]; long: boolean; hidden: number } {
  const look = plan.filter((r) => r.status !== "IN_STOCK");
  const stocked = plan.filter((r) => r.status === "IN_STOCK");
  const first = look.length > 0 ? 0 : FEW;
  const long = plan.length > WHOLE && stocked.length > first;
  const shown = long && !all ? stocked.slice(0, first) : stocked;
  return { rows: [...look, ...shown], long, hidden: stocked.length - shown.length };
}

/** A name such as "Milk 180ml (Sweetened + Low sugar)": the camera counts the kinds in the brackets as one product. */
export const countsTwoKinds = (name: string): boolean => /\([^()]*\S\s*\+\s*\S[^()]*\)/.test(name);

export const TWO_KINDS = "Both kinds are counted together";
