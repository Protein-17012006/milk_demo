// The photo window's list of places, the ones missed in most photos first (3.8).

import React from "react";
import { FOCUS_INSIDE } from "@/components/ui/Button";

interface PlaceListProps {
  places: { key: string; title: string }[];
  selected: string | null;
  onSelect: (key: string) => void;
}

export function PlaceList({ places, selected, onSelect }: PlaceListProps) {
  return (
    <ul aria-label="Places" className="flex flex-col gap-0.5">
      {places.map((place) => (
        <li key={place.key} data-model-place>
          <button
            type="button"
            aria-current={selected === place.key ? "true" : undefined}
            onClick={() => onSelect(place.key)}
            className={`w-full cursor-pointer rounded-lg px-2 py-1.5 text-left text-note text-[var(--text-primary)] max-md:min-h-11 ${selected === place.key ? "bg-[var(--surface-pill)] font-medium" : "hover:bg-[var(--surface-subtle)]"} ${FOCUS_INSIDE}`}
          >
            {place.title}
          </button>
        </li>
      ))}
    </ul>
  );
}
