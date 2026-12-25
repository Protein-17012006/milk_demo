"use client";

// The lines that open the lost part of the score's bar out to the columns of the lost groups. Only a drawing.

import React, { useEffect, useRef, useState } from "react";

export function GroupFunnel({ within }: { within: React.RefObject<HTMLDivElement | null> }) {
  const [paths, setPaths] = useState<{ fill: string; line: string } | null>(null);
  const drawn = useRef("");

  // after every render: the bar and the band come and go with the page's answer; the observer follows their sizes
  useEffect(() => {
    const box = within.current;
    if (!box) return;
    const draw = () => {
      const band = box.querySelector("[data-funnel-band]");
      const bar = box.querySelector("[data-model-bar]");
      const lost = bar?.querySelector('[data-part="missed"]') ?? bar?.querySelector('[data-part="wrong"]');
      let next: { fill: string; line: string } | null = null;
      if (band && bar && lost && band.getBoundingClientRect().height > 0) {
        const o = box.getBoundingClientRect();
        const b = bar.getBoundingClientRect();
        const z = band.getBoundingClientRect();
        const x1 = lost.getBoundingClientRect().left - o.left + 0.5;
        const x2 = b.right - o.left - 0.5;
        const left = z.left - o.left + 0.5;
        const [y0, y1, y2] = [b.bottom - o.top + 3, z.top - o.top, z.bottom - o.top];
        next = { fill: `M${x1} ${y0}V${y1}L${left} ${y2}H${x2}V${y0}Z`, line: `M${x1} ${y0}V${y1}L${left} ${y2}M${x2} ${y0}V${y2}` };
      }
      const key = next?.line ?? "";
      if (key !== drawn.current) {
        drawn.current = key;
        setPaths(next);
      }
    };
    const observer = new ResizeObserver(draw);
    observer.observe(box);
    draw();
    return () => observer.disconnect();
  });

  if (!paths) return null;
  return (
    <svg aria-hidden="true" className="pointer-events-none absolute inset-0 !mt-0 h-full w-full overflow-visible max-lg:hidden">
      <path d={paths.fill} fill="var(--mark)" opacity={0.07} />
      <path d={paths.line} fill="none" stroke="var(--mark)" strokeWidth={1} opacity={0.6} />
    </svg>
  );
}
