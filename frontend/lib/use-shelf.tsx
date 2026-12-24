"use client";

// The product list and the newest changes of the shelf as Home, Dashboard, Category and Settings hold them, and the answers
// the team gave to alerts here. The frame around the pages keeps one of each for all of them (lib/shelf-keeper.ts has the
// rules), so another page shows its numbers at once and two pages cannot say different things. A page that calls none of
// these hooks (Model) does not have anything read; Label asks for the product list only once its own list was read.

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { changeId } from "./alert-walk";
import { createApiClient, type ApiProduct, type ApiProductsResponse, type ApiShelfEvent, type ApiShelfEventsResponse, type ShelfVerdict } from "./api";
import { useAuth } from "./auth";
import { seenAgain, type SeenAgain } from "./check-shelf";
import { LIVE_REFRESH_MS } from "./config";
import { DEFAULT_DAYS } from "./over-time";
import { newestDisplay } from "./reading-line";
import { shelfKeeper, shelfOwner, type Held, type ShelfKeeper } from "./shelf-keeper";
import { shelfNowRows, type ShelfNowRow } from "./shelf-now";

/** The most changes one read of the API brings. */
export const CHANGES_LIMIT = 200;
/** The changes are read again with every new reading of the shelf; without one, this often, for the clock moves too. */
const CHANGES_EVERY_MS = 30 * 60_000;

export interface Kept<T> extends Held<T> {
  /** A read somebody asked for is on its way. */
  busy: boolean;
  /** Reads now, because somebody asked; resolves to the answer, or null when it failed. */
  reload: () => Promise<T | null>;
}
export type Shelf = Kept<ApiProductsResponse>;

interface Keepers {
  products: ShelfKeeper<ApiProductsResponse>;
  changes: ShelfKeeper<ApiShelfEventsResponse>;
}

/** By changeId: what the team answered since the site was opened, ahead of a list read before. */
interface Answers {
  given: Record<string, ShelfVerdict>;
  keep: (change: Pick<ApiShelfEvent, "store_id" | "event_key">, verdict: ShelfVerdict) => void;
}

const ShelfContext = createContext<(Keepers & { answers: Answers }) | null>(null);
const NO_ANSWERS: Answers["given"] = {};

const lastRead = (answer: ApiProductsResponse | null): string | null =>
  answer ? (newestDisplay(answer.displays ?? [])?.last_visible_at ?? answer.as_of ?? null) : null;

export function ShelfProvider({ children }: { children: React.ReactNode }) {
  const { user, isApproved, getIdToken } = useAuth();
  const owner = shelfOwner(user, isApproved);
  const start = () => {
    const api = createApiClient(getIdToken);
    const mayRead = owner !== null;
    return {
      owner,
      given: NO_ANSWERS,
      keepers: {
        products: shelfKeeper({ read: mayRead ? () => api.getProducts() : null, every: LIVE_REFRESH_MS }),
        changes: shelfKeeper({ read: mayRead ? () => api.getShelfEvents({ days: DEFAULT_DAYS, limit: CHANGES_LIMIT }) : null, every: CHANGES_EVERY_MS }),
      } satisfies Keepers,
    };
  };
  const [current, setCurrent] = useState(start);
  // in the same drawing as the new account: no page is ever drawn with the numbers of the one before
  if (current.owner !== owner) setCurrent(start());
  const { keepers, given } = current;
  const keep = useCallback<Answers["keep"]>((change, verdict) => setCurrent((c) => ({ ...c, given: { ...c.given, [changeId(change)]: verdict } })), []);
  const held = useMemo(() => ({ ...keepers, answers: { given, keep } }), [keepers, given, keep]);

  const before = useRef(keepers);
  useEffect(() => {
    if (before.current !== keepers) for (const old of Object.values(before.current)) old.stop();
    before.current = keepers;
    const { products, changes } = keepers;
    const look = () => {
      products.look();
      changes.look();
    };
    document.addEventListener("visibilitychange", look); // back on a tab left open since the morning: read at once
    let known = lastRead(products.state().data);
    const leave = products.subscribe(() => {
      const at = lastRead(products.state().data);
      if (at !== null && known !== null && at !== known) changes.stale(); // a newer reading may have brought a change
      known = at ?? known;
    });
    return () => {
      document.removeEventListener("visibilitychange", look);
      leave();
    };
  }, [keepers]);

  return <ShelfContext.Provider value={held}>{children}</ShelfContext.Provider>;
}

function useKeepers(): Keepers & { answers: Answers } {
  const keepers = useContext(ShelfContext);
  if (!keepers) throw new Error("useShelf must be used inside ShelfProvider");
  return keepers;
}

function useKept<T>(keeper: ShelfKeeper<T>, wanted = true): Kept<T> {
  const held = useSyncExternalStore(keeper.subscribe, keeper.state, keeper.state);
  const [busy, setBusy] = useState(false);
  useEffect(() => (wanted ? keeper.need() : undefined), [keeper, wanted]);
  const reload = useCallback(() => {
    setBusy(true);
    return keeper.reload().finally(() => setBusy(false));
  }, [keeper]);
  return { ...held, busy, reload };
}

/** The product list. wanted false: not needed yet, so nothing is read; what another page read is still handed over. */
export const useShelf = (wanted = true): Shelf => useKept(useKeepers().products, wanted);

/** The newest changes of the last 14 days, of every product, newest first. */
export const useShelfChanges = (): Kept<ApiShelfEventsResponse> => useKept(useKeepers().changes);

/** The answers of the team, wherever they were given: a product's card and the walk through the alerts know each other's. */
export const useAnswers = (): Answers => useKeepers().answers;

/** For what changes the plan or the catalogue: the list is read now, the changes when a page needs them. */
export function useShelfRenewal(): () => void {
  const { products, changes } = useKeepers();
  return useCallback(() => {
    void products.reload();
    changes.stale();
  }, [products, changes]);
}

/** How the shelf stands, product by product, worst first; null until it was read. seenOf: what the camera saw of a product
 * after it had been counted out. Every page that shows stock takes both from here, so they say the same. */
export function useShelfRows(): { rows: ShelfNowRow[] | null; seenOf: (product: ApiProduct) => SeenAgain | null } {
  const { data } = useShelf();
  const changes = useShelfChanges().data?.items;
  const seenOf = useCallback((product: ApiProduct) => seenAgain(product, changes ?? [], data?.displays), [changes, data]);
  const rows = useMemo(() => (data ? shelfNowRows(data.items, seenOf) : null), [data, seenOf]);
  return { rows, seenOf };
}
