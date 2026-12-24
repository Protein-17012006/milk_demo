// A product and its changes are the same thing in two places. Pointing at one, with the mouse or the keyboard, outlines
// the other in the system's own colour.

import type React from "react";

export interface Pointed {
  sku: string;
  /** The change pointed at; without it, the product's bay on the shelf. */
  change?: string;
}

const OUTLINE = "after:pointer-events-none after:absolute after:-inset-x-2.5 after:border-2 after:border-transparent data-on:after:border-[var(--mark)] has-[a:focus-visible]:after:border-[var(--focus)]";
/** The outline of a bay that is pointed at. The row is `relative` and sets data-on. */
export const FRAME = `${OUTLINE} after:-top-[1.5px] after:-bottom-[1.5px]`;
/** The same for a change, inside its two lines: two changes of one product stay two boxes. */
export const FRAME_APART = `${OUTLINE} after:top-[2px] after:bottom-[2px]`;

/** For the row: the mouse, or the keyboard on anything inside it. A finger points at nothing, it presses. */
export const pointing = (to: Pointed, onPoint: (to: Pointed | null) => void) => ({
  onPointerEnter: (e: React.PointerEvent) => {
    if (e.pointerType === "mouse") onPoint(to);
  },
  onPointerLeave: (e: React.PointerEvent) => {
    if (e.pointerType === "mouse") onPoint(null);
  },
  onFocus: (e: React.FocusEvent) => {
    if (e.target.matches(":focus-visible")) onPoint(to);
  },
  onBlur: () => onPoint(null),
});
