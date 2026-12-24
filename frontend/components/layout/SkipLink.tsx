"use client";

// The first thing the keyboard meets on every page, before the menu: on Home and the Dashboard it leads to the first
// product of the shelf, elsewhere to the page itself. It is drawn only while the keyboard is on it.

import React from "react";
import { usePathname } from "next/navigation";
import { SHELF_ID } from "@/lib/links";

export const PAGE_ID = "page";
const WITH_SHELF = /^\/(home|dashboard)\/?$/;

export function SkipLink() {
  const shelf = WITH_SHELF.test(usePathname());
  return (
    <a
      href={`#${shelf ? SHELF_ID : PAGE_ID}`}
      onClick={(e) => {
        e.preventDefault();
        const place = document.getElementById(SHELF_ID) ?? document.getElementById(PAGE_ID);
        (place?.querySelector<HTMLElement>("[data-sku-row] a") ?? place)?.focus();
      }}
      className="fixed left-3 top-3 z-50 rounded-full border border-[var(--border-strong)] bg-[var(--surface-elevated)] px-4 py-2.5 text-body font-medium text-[var(--text-primary)] outline-2 outline-offset-2 outline-[var(--focus)] not-focus:sr-only"
    >
      {shelf ? "Skip to shelf" : "Skip to page"}
    </a>
  );
}
