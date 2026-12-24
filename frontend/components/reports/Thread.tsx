"use client";

// The line from a change to its product's bay, drawn while one of the two is pointed at and only where they stand
// side by side. It reads the places of the rows, so it is right whatever their heights.

import React, { useLayoutEffect, useRef } from "react";
import type { Pointed } from "./pointing";

const OUT = 10; // how far the outline of a row stands out of it

export function Thread({ pointed }: { pointed: Pointed | null }) {
  const path = useRef<SVGPathElement>(null);
  useLayoutEffect(() => {
    const line = path.current;
    const box = line?.ownerSVGElement?.parentElement;
    if (!line || !box) return;
    const at = box.getBoundingClientRect();
    const bay = box.querySelector("[data-sku-row][data-on]")?.getBoundingClientRect();
    const changes = [...box.querySelectorAll("[data-event-fold][data-on]")].map((c) => c.getBoundingClientRect());
    line.setAttribute(
      "d",
      bay
        ? changes
            .filter((c) => c.left - OUT > bay.right + OUT)
            .map((c) => {
              const [x1, x2] = [bay.right + OUT - at.left, c.left - OUT - at.left];
              const [y1, y2] = [(bay.top + bay.bottom) / 2 - at.top, (c.top + c.bottom) / 2 - at.top];
              return `M${x1} ${y1}H${(x1 + x2) / 2}V${y2}H${x2}`;
            })
            .join("")
        : ""
    );
  }, [pointed]);
  return (
    <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full overflow-visible">
      <path ref={path} fill="none" stroke="var(--mark)" strokeWidth="2" />
    </svg>
  );
}
