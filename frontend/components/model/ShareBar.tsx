// The bar of right (grey), missed (hollow orange) and called something else (orange). The same length wherever it is.

import React from "react";
import { barLabel, barParts, type BarPart } from "@/lib/model-picture";

interface ShareBarProps {
  right: number;
  missed: number;
  wrong: number;
  /** What the three numbers are of, said aloud before them: "Of 100 units", "18 Dec". */
  label: string;
  /** A small sample. */
  pale?: boolean;
  /** A score that may not hold any more: no colour. */
  grey?: boolean;
  /** Its height in pixels. */
  height?: 12 | 24;
  className?: string;
}

const PARTS: Record<BarPart["kind"], { colour: string; grey: string }> = {
  right: { colour: "bg-[var(--right-bar)]", grey: "bg-[var(--right-bar)]" },
  missed: { colour: "border-2 border-[var(--mark)]", grey: "border-2 border-[var(--text-muted)]" },
  wrong: { colour: "bg-[var(--mark)]", grey: "bg-[var(--text-secondary)]" },
};

export function ShareBar({ right, missed, wrong, label, pale = false, grey = false, height = 24, className = "" }: ShareBarProps) {
  return (
    <div
      role="img"
      aria-label={barLabel(label, right, missed, wrong)}
      data-model-bar={grey ? "grey" : pale ? "pale" : "full"}
      className={`flex w-full gap-0.5 ${height === 12 ? "h-3" : "h-6"} ${pale ? "opacity-55" : ""} ${className}`}
    >
      {barParts(right, missed, wrong).map((part) => (
        <span key={part.kind} data-part={part.kind} style={{ flexGrow: part.value }} className={`min-w-[3px] basis-0 rounded ${PARTS[part.kind][grey ? "grey" : "colour"]}`} />
      ))}
    </div>
  );
}
