"use client";

import React from "react";
import { Kbd } from "./ProductPicker";

/** The line of a look back (a finished frame opened from the day strip): what the frame is, and the way back to the
 * frame the person was on, which Esc also takes; none (`onBack` null) once that frame is gone (its look-back save
 * closed it), when the footer's Next frame is the one way on. */
export function LookBackLine({ text, busy, onBack }: { text: string; busy: boolean; onBack: (() => void) | null }) {
  return (
    <div
      data-look-back
      className="flex items-center gap-3 border-b border-[var(--border-subtle)] bg-[var(--surface-pill)] px-4 py-2 text-[12.5px] text-[var(--text-primary)]"
    >
      <span>{text}</span>
      {onBack && (
        <button
          type="button"
          data-back
          disabled={busy}
          onClick={onBack}
          className="ml-auto inline-flex h-8 shrink-0 cursor-pointer items-center justify-center rounded-full border border-[var(--border-strong)] bg-[var(--canvas-bg)] px-3 text-[12px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] disabled:cursor-wait disabled:opacity-50"
        >
          Back to your frame
          <span className="ml-2">
            <Kbd>Esc</Kbd>
          </span>
        </button>
      )}
    </div>
  );
}
