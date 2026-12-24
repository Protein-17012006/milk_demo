// A product and its changes are the same thing in two places. Pointing at one, with the mouse or the keyboard, outlines
// the other in the system's own colour.

import type React from "react";

export interface Pointed {
  sku: string;
  /** The change pointed at; without it, the product's bay on the shelf. */
  change?: string;
}

/** The outline of a row that is pointed at. The row is `relative` and sets data-on. */
export const FRAME =
  "after:pointer-events-none after:absolute after:-inset-x-2.5 after:-top-[1.5px] after:-bottom-[1.5px] after:border-2 after:border-transparent data-on:after:border-[var(--mark)] has-[a:focus-visible]:after:border-[var(--focus)]";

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
