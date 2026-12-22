"use client";

// One change of the shelf in two or three short lines, with the repeats it stands for. "What changed" and
// "All changes" both draw with it.

import React, { useState } from "react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeText, changeTime, earlierText, gapText, type EventFold } from "@/lib/changes";
import { reliabilityLine } from "@/lib/reliability-ui";
import { Button } from "@/components/ui/Button";

/** The reliability line is left out under each change when the list says once that nothing is rated. */
export const NONE_RATED = "Reliability: not rated yet, too few checked photos in the last 14 days.";
export const allUnrated = (items: ApiShelfEvent[]): boolean => items.length > 0 && items.every((e) => e.badge === "insufficient");

export const changeId = (e: ApiShelfEvent): string => `${e.store_id}|${e.event_key}`;

interface RowProps {
  now: Date;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  unrated: boolean;
  onPhotos: (e: ApiShelfEvent) => void;
}

function Change({ item, now, showStore, unrated, onPhotos }: RowProps & { item: ApiShelfEvent }) {
  const gap = gapText(item);
  return (
    <article data-shelf-event={item.type} className="flex items-end justify-between gap-3">
      <div className="min-w-0">
        <h3 className="truncate text-body font-medium text-[var(--text-primary)]">{item.sku_name}</h3>
        <p className="text-note text-[var(--text-secondary)]">
          {changeText(item)} · {changeTime(item, now)}
          {showStore && ` · ${item.store_name}`}
        </p>
        {gap && (
          <p data-shelf-event-gap className="text-note text-[var(--text-muted)]">
            {gap}
          </p>
        )}
        {!unrated && item.badge && (
          <p data-reliability={item.badge} className="text-note text-[var(--text-muted)]">
            {reliabilityLine(item.badge)}
          </p>
        )}
      </div>
      <Button size={32} onClick={() => onPhotos(item)}>
        Photos
      </Button>
    </article>
  );
}

/** openable: "+3 earlier" is a button that lists them; otherwise it only says how many there are. */
export function ChangeRow({ fold, openable = false, ...row }: RowProps & { fold: EventFold<ApiShelfEvent>; openable?: boolean }) {
  const [open, setOpen] = useState(false);
  const more = earlierText(fold.earlier.length);
  return (
    <li data-event-fold className="space-y-1 py-3">
      <Change item={fold.head} {...row} />
      {more &&
        (openable ? (
          <Button kind="quiet" size={32} data-event-earlier aria-expanded={open} onClick={() => setOpen((o) => !o)} className="-ml-3">
            {open ? "Hide earlier" : more}
          </Button>
        ) : (
          <p data-event-earlier className="text-note text-[var(--text-muted)]">
            {more}
          </p>
        ))}
      {open && (
        <div className="space-y-3 border-l-2 border-[var(--border-subtle)] pl-3">
          {fold.earlier.map((item) => (
            <Change key={changeId(item)} item={item} {...row} />
          ))}
        </div>
      )}
    </li>
  );
}
