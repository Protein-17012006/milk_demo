"use client";

// The one place that says what the numbers mean, folded away until asked for. Kept true to backend/shelf.py.

import React from "react";
import { ChevronRight } from "lucide-react";
import { FOCUS } from "@/components/ui/Button";

const LINES = [
  "The shelf is read every 5 minutes in opening hours. A reading takes a few photos, seconds apart; the number shown is the middle of the last three.",
  "Low: 1 or 2 units left. Out of stock: none left.",
  "Check the shelf: the count is 0, but the camera saw the product again in the half hour before the last reading. Somebody has to look.",
  "Not in view: the camera cannot see the product's place, so it does not count as out of stock.",
  "Each day lists four things, once two readings in a row show them (10 minutes). Out of stock: the last unit is gone. Low: from 3 or more units down to 1 or 2. Count fell: 3 or more units fewer, with 3 or more still there. Restocked: 2 or more units more.",
  "A smaller move, such as one unit put back, is counted but not listed. So the shelf can show another number than the last change of a product.",
  "In stock for a share of opening hours: of all readings in opening hours, those in which a product this store tracks had at least 1 unit.",
  "Count reliability: how often the count was right on the photos checked in the last 14 days. It says nothing about the goods.",
];

export function HowNumbersAreMade() {
  return (
    <details
      data-how-numbers
      className="group scroll-my-4 px-5 text-body text-[var(--text-muted)]"
      onToggle={(e) => e.currentTarget.open && e.currentTarget.scrollIntoView({ block: "nearest" })}
      onKeyDown={(e) => {
        if (e.key === "Escape") e.currentTarget.open = false;
      }}
    >
      <summary className={`flex w-fit cursor-pointer list-none items-center gap-1.5 py-1 [&::-webkit-details-marker]:hidden hover:text-[var(--text-primary)] ${FOCUS}`}>
        <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--text-muted)] transition-transform group-open:rotate-90 motion-reduce:transition-none" />
        How these numbers are made
      </summary>
      <ul className="max-w-[78ch] space-y-1.5 pb-2 pt-1 text-[var(--text-secondary)]">
        {LINES.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </details>
  );
}
