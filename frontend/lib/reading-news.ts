// What a new reading brings that is worth a look: a product that ran out, one that went low, and one that is back. The
// Dashboard passes a light over those rows once; every other number only changes.
// More than half of the readings move a number by one, because the camera sees the shelf a little differently: a light
// for each of them would be a lamp that flickers all day.

import type { ShelfNowRow, StockStatus } from "./shelf-now";

type Row = Pick<ShelfNowRow, "skuId" | "status">;

/** From one state to the other: something to look at? A place the camera did not see before tells of no change. */
function tells(before: StockStatus, after: StockStatus): boolean {
  if (before === after || before === "NOT_IN_VIEW" || after === "NOT_IN_VIEW") return false;
  return after === "OOS" || before === "OOS" || (after === "LOW" && before === "IN_STOCK");
}

/** The products to look at, in the order of the shelf. A product that was not on the plan before is no news. */
export function readingNews(before: Row[], after: Row[]): string[] {
  const was = new Map(before.map((r) => [r.skuId, r.status]));
  return after.flatMap((r) => {
    const status = was.get(r.skuId);
    return status !== undefined && tells(status, r.status) ? [r.skuId] : [];
  });
}
