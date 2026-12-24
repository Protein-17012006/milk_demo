"use client";

// The team's queue of readings, for a page that opens them: read when it is wanted and again with every new reading of
// the shelf, so a product's card knows whether its reading waits for an answer.

import { useCallback, useEffect, useRef, useState } from "react";
import { createApiClient, type ApiReviewQueueItem } from "./api";
import { useAuth } from "./auth";

/** The photo links in the queue live 15 minutes. */
const LINK_OLD_MS = 10 * 60_000;

export interface ReviewQueue {
  /** null until it was read. */
  items: ApiReviewQueueItem[] | null;
  failed: boolean;
  /** Reads it now; resolves to the readings, or null when that failed. */
  reread: () => Promise<ApiReviewQueueItem[] | null>;
  /** The photos in it may not open any more. */
  isOld: () => boolean;
}

/** readAt: when the shelf was last read; null while that is not known, and then nothing is read yet. */
export function useReviewQueue(wanted: boolean, readAt: string | null): ReviewQueue {
  const { getIdToken } = useAuth();
  const [queue, setQueue] = useState<{ items: ApiReviewQueueItem[] | null; failed: boolean }>({ items: null, failed: false });
  const at = useRef(0);
  const newest = useRef(0); // an older answer that comes late is dropped

  const reread = useCallback(() => {
    const call = ++newest.current;
    return createApiClient(getIdToken)
      .getReviewQueue()
      .then(
        ({ items }) => {
          if (call === newest.current) {
            at.current = Date.now();
            setQueue({ items, failed: false });
          }
          return items;
        },
        () => {
          if (call === newest.current) setQueue((held) => ({ ...held, failed: true }));
          return null;
        }
      );
  }, [getIdToken]);

  useEffect(() => {
    if (wanted && readAt !== null) void reread();
  }, [wanted, reread, readAt]);

  const isOld = useCallback(() => Date.now() - at.current > LINK_OLD_MS, []);
  return { ...queue, reread, isOld };
}
