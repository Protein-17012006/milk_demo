// What Home shows of the shelf: every product that is short, one that has just come back, and how many more there are.

import { restockedText } from "./shelf-notes.ts";
import { needsLook, type ShelfNowRow } from "./shelf-now.ts";

/** So many of a long list; two more than this are shown too. */
const MOST = 12;

export interface HomeShelf {
  rows: ShelfNowRow[];
  /** The products that came back in the last half hour, with what their row says. */
  back: Map<string, string>;
  /** In place of a list of what is short. */
  quiet: string | null;
  /** What is not on show: "3 more in stock"; null when that is said already. */
  rest: string | null;
}

export function homeShelf(plan: ShelfNowRow[], changes: Parameters<typeof restockedText>[1], now: Date, old: boolean): HomeShelf {
  const look = needsLook(plan);
  const back = new Map<string, string>();
  for (const row of old ? [] : plan) {
    const text = restockedText(row, changes, now);
    if (text) back.set(row.skuId, text);
  }
  const shown = look.length <= MOST + 2 ? look : look.slice(0, MOST);
  const hidden = look.length - shown.length;
  const stocked = plan.length - look.length - back.size;
  const rest = [hidden > 0 && `${hidden} more need a look`, stocked > 0 && `${stocked} more in stock`].filter(Boolean).join(", ");
  const quiet =
    look.length > 0 || plan.length === 0
      ? null
      : plan.length === 1
        ? `The one product ${old ? "was in stock at the last reading" : "is in stock"}.`
        : `All ${plan.length} products ${old ? "were in stock at the last reading" : "in stock"}.`;
  return { rows: [...shown, ...plan.filter((r) => back.has(r.skuId))], back, quiet, rest: quiet ? null : rest || null };
}
