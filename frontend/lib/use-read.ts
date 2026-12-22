"use client";

// One read of the API for a part of a page: kept by what was asked (key), so going back to a filter or a tab shows it
// at once, and read again when stamp moves. A read that fails keeps what was on show.

import { useCallback, useEffect, useRef, useState } from "react";

export interface Read<T> {
  /** undefined until this key has had an answer. */
  data: T | undefined;
  /** The newest read of this key failed. */
  failed: boolean;
  reload: () => void;
}

/** key null: nothing to read yet (signed out, or not the team's). */
export function useRead<T>(key: string | null, stamp: string, load: () => Promise<T>): Read<T> {
  const [got, setGot] = useState<Record<string, { data?: T; failed: boolean }>>({});
  const [attempt, setAttempt] = useState(0);
  const asked = useRef(new Map<string, string>()); // per key, the stamp of the newest read

  // `load` is new on most drawings; asked.current keeps that from reading twice.
  useEffect(() => {
    if (key === null || asked.current.get(key) === stamp) return;
    asked.current.set(key, stamp);
    const newest = () => asked.current.get(key) === stamp;
    load().then(
      (data) => {
        if (newest()) setGot((g) => ({ ...g, [key]: { data, failed: false } }));
      },
      () => {
        if (newest()) setGot((g) => ({ ...g, [key]: { data: g[key]?.data, failed: true } }));
      }
    );
  }, [key, stamp, attempt, load]);

  const reload = useCallback(() => {
    if (key === null) return;
    asked.current.delete(key);
    setGot((g) => (g[key] ? { ...g, [key]: { data: g[key].data, failed: false } } : g));
    setAttempt((n) => n + 1);
  }, [key]);

  const current = key === null ? undefined : got[key];
  return { data: current?.data, failed: current?.failed ?? false, reload };
}
