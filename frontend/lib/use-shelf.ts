"use client";

// The product list as Home, Dashboard and Category hold it: read on opening, then once a minute while the tab is in
// sight. A refresh that fails keeps the numbers on show; their time under the title says how old they are.

import { useCallback, useEffect, useRef, useState } from "react";
import { createApiClient, type ApiProductsResponse } from "./api";
import { useAuth } from "./auth";
import { LIVE_REFRESH_MS } from "./config";

export interface Shelf {
  /** null until the first answer. */
  data: ApiProductsResponse | null;
  /** The newest read failed; data, if any, is of an earlier one. */
  failed: boolean;
  /** When data was read (ms since epoch): the photo links in it live 15 minutes. */
  loadedAt: number;
  /** A read asked for through reload is on its way. */
  busy: boolean;
  /** Reads now; resolves to the answer, or null when it failed. */
  reload: () => Promise<ApiProductsResponse | null>;
}

export function useShelf(): Shelf {
  const { isApproved, getIdToken } = useAuth();
  const [state, setState] = useState<Omit<Shelf, "reload" | "busy">>({ data: null, failed: false, loadedAt: 0 });
  const newest = useRef(0); // an older answer that comes late is dropped

  const [busy, setBusy] = useState(false);

  const read = useCallback((): Promise<ApiProductsResponse | null> => {
    const call = ++newest.current;
    return createApiClient(getIdToken)
      .getProducts()
      .then(
        (data) => {
          if (call === newest.current) setState({ data, failed: false, loadedAt: Date.now() });
          return data;
        },
        () => {
          if (call === newest.current) setState((s) => ({ ...s, failed: true }));
          return null;
        }
      );
  }, [getIdToken]);

  const reload = useCallback(() => {
    setBusy(true);
    return read().finally(() => setBusy(false));
  }, [read]);

  useEffect(() => {
    if (!isApproved) return;
    void read();
    let last = Date.now();
    const again = () => {
      if (document.visibilityState !== "visible" || Date.now() - last < LIVE_REFRESH_MS - 1000) return;
      last = Date.now();
      void read();
    };
    const timer = window.setInterval(again, LIVE_REFRESH_MS);
    document.addEventListener("visibilitychange", again); // back on a tab left open since the morning: read at once
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
    };
  }, [isApproved, read]);

  return { ...state, busy, reload };
}
