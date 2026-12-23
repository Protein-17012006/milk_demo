"use client";

// Whether something has only just come on the page. A press in that moment was meant for what stood there before: it is
// the second half of a double click.

import { useCallback, useEffect, useRef } from "react";

const JUST_SHOWN_MS = 400;

/** what: changes when something new is shown. The function returned says whether that was a moment ago. */
export function useJustShown(what?: unknown): () => boolean {
  const at = useRef(0);
  useEffect(() => {
    at.current = performance.now();
  }, [what]);
  return useCallback(() => performance.now() - at.current < JUST_SHOWN_MS, []);
}
