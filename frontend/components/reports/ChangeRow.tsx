"use client";

// One change of the shelf in two or three short lines, with the repeats it stands for. "What changed" and
// "All changes" both draw with it.

import React, { useState } from "react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeText, changeTime, earlierText, gapText, type EventFold } from "@/lib/changes";
import { reliabilityLine } from "@/lib/reliability-ui";
import { Button } from "@/components/ui/Button";

/** Then the list says it once, and the changes leave their Reliability line out. */
export const allUnrated = (items: ApiShelfEvent[]): boolean => items.length > 0 && items.every((e) => e.badge === "insufficient");

interface RowProps {
  now: Date;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  unrated: boolean;
  onPhotos: (e: ApiShelfEvent) => void;
}

/** more: "+3 earlier", said on the line of the change it belongs to. */
function Change({ item, more, now, showStore, unrated, onPhotos }: RowProps & { item: ApiShelfEvent; more?: string | null }) {
  const gap = gapText(item);
  return (
    <article data-shelf-event={item.type} className="flex items-end justify-between gap-3">
      <div className="min-w-0">
        <h3 className="line-clamp-3 text-body font-medium text-[var(--text-primary)]">{item.sku_name}</h3>
        <p className="text-note text-[var(--text-secondary)]">
          {changeText(item)} · {changeTime(item, now)}
          {showStore && ` · ${item.store_name}`}
          {more && <span data-event-earlier> · {more}</span>}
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
      <Button size={32} aria-label={`Photos of ${item.sku_name}`} onClick={() => onPhotos(item)}>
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
    <li data-event-fold className="space-y-1 py-2.5">
      <Change item={fold.head} more={openable ? null : more} {...row} />
      {more && openable && (
        <Button kind="quiet" size={32} data-event-earlier aria-expanded={open} onClick={() => setOpen((o) => !o)} className="-ml-3">
          {open ? "Hide earlier" : more}
        </Button>
      )}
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
