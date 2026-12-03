"use client";

import React from "react";
import { Kbd } from "./ProductPicker";

/** The line of a look back (a finished frame opened from the day strip): what the frame is, and the way back to the
 * frame the person was on, which Esc also takes; none (`onBack` null) once that frame is gone (its look-back save
 * closed it), when the footer's Next frame is the one way on. */
export function LookBackLine({ text, busy, onBack }: { text: string; busy: boolean; onBack: (() => void) | null }) {
  return (
    <div data-look-back className="flex items-center gap-3 bg-[#E0F2FE] px-4 py-2 text-[12.5px] text-[#075985]">
      <span>{text}</span>
      {onBack && (
        <button
          type="button"
          data-back
          disabled={busy}
          onClick={onBack}
          className="ml-auto shrink-0 cursor-pointer rounded-[8px] border border-[#7DD3FC] bg-white px-3 py-1 font-semibold text-[#0C4A6E] hover:bg-[#F0F9FF] disabled:cursor-wait disabled:opacity-60"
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
