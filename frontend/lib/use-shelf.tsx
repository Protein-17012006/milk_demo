"use client";

// The product list as Home, Dashboard, Category and Settings hold it. The frame around the pages keeps one for all of
// them (lib/shelf-keeper.ts has the rules), so another page shows its numbers at once. A page that does not call useShelf
// (Model, Label) does not have it read.

import React, { createContext, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createApiClient, type ApiProductsResponse } from "./api";
import { useAuth } from "./auth";
import { LIVE_REFRESH_MS } from "./config";
import { shelfKeeper, shelfOwner, type Held, type ShelfKeeper } from "./shelf-keeper";

export interface Shelf extends Held<ApiProductsResponse> {
  /** A read somebody asked for is on its way. */
  busy: boolean;
  /** Reads now, because somebody asked; resolves to the answer, or null when it failed. */
  reload: () => Promise<ApiProductsResponse | null>;
}

const ShelfContext = createContext<ShelfKeeper<ApiProductsResponse> | null>(null);

export function ShelfProvider({ children }: { children: React.ReactNode }) {
  const { user, isApproved, getIdToken } = useAuth();
  const owner = shelfOwner(user, isApproved);
  const start = () => ({
    owner,
    keeper: shelfKeeper({ read: owner === null ? null : () => createApiClient(getIdToken).getProducts(), every: LIVE_REFRESH_MS }),
  });
  const [current, setCurrent] = useState(start);
  // in the same drawing as the new account: no page is ever drawn with the numbers of the one before
  if (current.owner !== owner) setCurrent(start());
  const { keeper } = current;

  const before = useRef(keeper);
  useEffect(() => {
    if (before.current !== keeper) before.current.stop();
    before.current = keeper;
    document.addEventListener("visibilitychange", keeper.look); // back on a tab left open since the morning: read at once
    return () => document.removeEventListener("visibilitychange", keeper.look);
  }, [keeper]);

  return <ShelfContext.Provider value={keeper}>{children}</ShelfContext.Provider>;
}

export function useShelf(): Shelf {
  const keeper = useContext(ShelfContext);
  if (!keeper) throw new Error("useShelf must be used inside ShelfProvider");
  const held = useSyncExternalStore(keeper.subscribe, keeper.state, keeper.state);
  const [busy, setBusy] = useState(false);
  useEffect(() => keeper.need(), [keeper]);
  const reload = useCallback(() => {
    setBusy(true);
    return keeper.reload().finally(() => setBusy(false));
  }, [keeper]);
  return { ...held, busy, reload };
}
