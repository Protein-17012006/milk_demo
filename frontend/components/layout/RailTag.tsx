"use client";

// The menu is a price rail: a line of steel along which the names of the pages stand. The open page has a lit tag clipped
// on the rail. Going to another page, the page is there at once and the tag slides to its name.

import React, { useLayoutEffect, useRef } from "react";

const SLIDE_MS = 150;

/** Inside the link of the open page, under its words; the link is `relative` and its menu `isolate`. className: where the
 * tag ends on the rail, and its bright edge there. */
export function RailTag({ className }: { className: string }) {
  return (
    <span
      data-rail-tag
      aria-hidden="true"
      className={`absolute -z-10 rounded-[2px] border-[1.5px] border-[var(--steel)] bg-[var(--surface-elevated)] bg-[radial-gradient(75%_190%_at_100%_50%,var(--lamp),transparent)] shadow-[0_0_20px_var(--lamp)] ${className}`}
    />
  );
}

/** For the menu: slides the tag from the link it was on. active: the address of the open page. */
export function useTagSlide<T extends HTMLElement>(active: string | undefined) {
  const menu = useRef<T>(null);
  const was = useRef(active);
  useLayoutEffect(() => {
    const from = was.current;
    was.current = active;
    if (!from || !active || from === active || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const link = (href: string) => menu.current?.querySelector(`[data-page="${href}"]`)?.getBoundingClientRect();
    const [a, b] = [link(from), link(active)];
    const tag = menu.current?.querySelector<HTMLElement>("[data-rail-tag]");
    if (!a?.width || !b?.width || !tag) return; // the other menu, which this screen does not show
    const width = tag.offsetWidth;
    tag.animate(
      [
        { transform: `translate(${a.left - b.left}px, ${a.top - b.top}px)`, width: `${width + a.width - b.width}px` },
        { transform: "none", width: `${width}px` },
      ],
      { duration: SLIDE_MS, easing: "cubic-bezier(0.2, 0.75, 0.25, 1)" }
    );
  }, [active]);
  return menu;
}
