// The photo window's list of places, the ones missed in most photos first (3.8).

import React from "react";

interface PlaceListProps {
  places: { key: string; title: string }[];
  selected: string | null;
  onSelect: (key: string) => void;
}

export function PlaceList({ places, selected, onSelect }: PlaceListProps) {
  return (
    <ul>
      {places.map((place) => (
        <li key={place.key} data-model-place>
          <button type="button" aria-pressed={selected === place.key} onClick={() => onSelect(place.key)}>
            {place.title}
          </button>
        </li>
      ))}
    </ul>
  );
}
