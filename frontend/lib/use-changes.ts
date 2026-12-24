"use client";

// Every change of a period and category, for the table of how often each product ran out: read only while somebody has the
// period open, a page after the other until there is no older one.

import type { ApiShelfEvent, ApiShelfEventsResponse, createApiClient } from "./api";
import { DEFAULT_DAYS } from "./over-time";
import { useRead, type Read } from "./use-read";
import { CHANGES_LIMIT } from "./use-shelf";

export interface PeriodChanges {
  /** Newest first. */
  items: ApiShelfEvent[];
  /** There is no older one in the period. */
  complete: boolean;
  /** The period holds more than is read on purpose; without it, what is missing could not be read. */
  tooMany: boolean;
}

/** 14 days are two pages or so and are always read whole; of 90 days the first three, and what is longer is not shown. */
const mostPages = (days: number): number => (days > DEFAULT_DAYS ? 3 : 25);

interface Asked {
  open: boolean;
  days: number;
  /** "" for every category. */
  category: string;
  stamp: string;
  /** The first page, where the pages of the site hold it already. */
  first: ApiShelfEventsResponse | null;
}

export function usePeriodChanges(api: ReturnType<typeof createApiClient>, { open, days, category, stamp, first }: Asked): Read<PeriodChanges> {
  const read = (cursor?: string) => api.getShelfEvents({ days, category: category || undefined, limit: CHANGES_LIMIT, cursor });
  return useRead(open ? `${days}|${category}` : null, stamp, async () => {
    let page = first ?? (await read());
    const items = [...page.items];
    for (let n = 1; page.next_cursor && n < mostPages(days); n++) {
      try {
        page = await read(page.next_cursor);
      } catch {
        return { items, complete: false, tooMany: false }; // what was read stays, and the table says that it is not all
      }
      items.push(...page.items);
    }
    return { items, complete: page.next_cursor === null, tooMany: page.next_cursor !== null };
  });
}
