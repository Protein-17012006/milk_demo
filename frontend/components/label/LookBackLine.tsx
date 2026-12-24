"use client";

import React from "react";
import { Button } from "@/components/ui/Button";
import { Kbd } from "./ProductPicker";

/** The line of a look back (a finished frame opened from the day strip): what the frame is, and the way back to the
 * frame the person was on, which Esc also takes; none (`onBack` null) once that frame is gone (its look-back save
 * closed it), when the footer's Next frame is the one way on. */
export function LookBackLine({ text, busy, onBack }: { text: string; busy: boolean; onBack: (() => void) | null }) {
  return (
    <div
      data-look-back
      className="flex items-center gap-3 border-b border-[var(--border-subtle)] bg-[var(--surface-pill)] px-4 py-2 text-body text-[var(--text-primary)]"
    >
      <span>{text}</span>
      {onBack && (
        <Button size={32} data-back disabled={busy} onClick={onBack} className="ml-auto">
          Back to your frame
          <Kbd>Esc</Kbd>
        </Button>
      )}
    </div>
  );
}
