"use client";

// What the marks on a photo mean, with how many of each this photo has, and how many the cut leaves out.

import React from "react";
import { usePhoto } from "@/components/common/BoxedPhoto";
import { cropRegion, legendCounts, type Mark, type MarkResult, type Spot } from "@/lib/model-picture";

interface MarkLegendProps {
  marks: Mark[];
  /** The same url, around, size and ratio as the MarkedPhoto above it: they say which marks are outside the cut. */
  url: string | null;
  around?: Spot[];
  size?: number;
  ratio?: number;
  /** false: this photo's missed units were not marked. */
  missedMarked?: boolean;
}

/** The shape of each mark, the same in the legend and in the place's strip. */
export const MARK_SHAPES: Record<MarkResult, string> = {
  right: "rounded-full bg-white ring-1 ring-[var(--text-muted)]",
  missed: "rounded-full border-2 border-[var(--mark)]",
  wrong_name: "bg-[var(--mark)]",
  hidden: "rounded-full bg-[var(--text-muted)]",
  not_judged: "rounded-full bg-[var(--text-muted)]",
};

const KINDS: { result: MarkResult; words: string }[] = [
  { result: "right", words: "right" },
  { result: "missed", words: "missed" },
  { result: "wrong_name", words: "called something else" },
  { result: "hidden", words: "too hidden to name" },
  { result: "not_judged", words: "not judged" },
];

export function MarkLegend({ marks, url, around, size, ratio, missedMarked = true }: MarkLegendProps) {
  const photo = usePhoto(url);
  const loaded = photo === "loading" || photo === "failed" ? null : photo;
  const counts = legendCounts(marks, loaded ? cropRegion(around, loaded, { size, ratio }) : { x: 0, y: 0, w: Infinity, h: Infinity });
  return (
    <div data-model-legend className="text-note text-[var(--text-secondary)]">
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {KINDS.filter((k) => counts[k.result] > 0).map((k) => (
          <li key={k.result} data-legend={k.result} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={`h-2.5 w-2.5 ${MARK_SHAPES[k.result]}`} />
            {counts[k.result]} {k.words}
          </li>
        ))}
      </ul>
      {counts.outside > 0 && <p className="mt-1">{`${counts.outside} of them ${counts.outside === 1 ? "is" : "are"} outside this crop.`}</p>}
      {!missedMarked && <p className="mt-1">Missed units were not marked in this photo.</p>}
    </div>
  );
}
