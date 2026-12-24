// The one place that says what the numbers mean, folded away until asked for. Kept true to backend/shelf.py.

import React from "react";

const LINES = [
  "The shelf is read every 5 minutes in opening hours. A reading takes a few photos, seconds apart; the number shown is the middle of the last three.",
  "Low: 1 or 2 units left. Out of stock: none left.",
  "Not in view: the camera cannot see the product's place, so it does not count as out of stock.",
  "What changed lists four things, each once two readings in a row show it (10 minutes). Out of stock: the last unit is gone. Low: from 3 or more units down to 1 or 2. Dropped: 3 or more units fewer, with 3 or more still there. Restocked: 2 or more units more.",
  "A smaller move, such as one unit put back, is counted but not listed. So the shelf can show another number than a product's last change; that change then says it: now 3.",
  "On-shelf availability: the share of readings in opening hours where a product on the plan had at least 1 unit.",
  "Reliability: how often the count was right on the photos checked in the last 14 days.",
];

export function HowNumbersAreMade() {
  return (
    <details data-how-numbers className="text-body text-[var(--text-secondary)]">
      <summary className="w-fit cursor-pointer py-2 font-medium hover:text-[var(--text-primary)]">How these numbers are made</summary>
      <ul className="max-w-[78ch] space-y-1.5">
        {LINES.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </details>
  );
}
