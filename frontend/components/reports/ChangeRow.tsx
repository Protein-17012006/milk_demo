"use client";

// One change of "All changes": a unit of the product, the number before and after, what happened and when, and the
// repeats of the same day it stands for. Its day stands above the list, so a row says only the hour.

import React, { useId, useState } from "react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeText, earlierText, gapText, levels, type EventFold } from "@/lib/changes";
import { clockOf, timesText } from "@/lib/photo-days";
import { reliabilityLine } from "@/lib/reliability-ui";
import { unitPicture, type UnitPicture } from "@/lib/unit-picture";
import { Unit } from "@/components/common/ShelfParts";
import { Button } from "@/components/ui/Button";

/** Then the list says it once, and the changes leave their Reliability line out. */
export const allUnrated = (items: ApiShelfEvent[]): boolean => items.length > 0 && items.every((e) => e.badge === "insufficient");

/** The picture, the two numbers, the words, Photos. A repeat has the same columns without the picture. */
const COLUMNS = "grid grid-cols-[22px_44px_minmax(0,1fr)_auto] gap-x-3 max-sm:gap-x-2 [--mm:0.28px]";

/** A key brings the button out from under the heading of its day, with its whole outline. */
const REACHED = "scroll-mb-3 scroll-mt-16";

function Levels({ item }: { item: ApiShelfEvent }) {
  const level = levels(item);
  return (
    <p className="whitespace-nowrap text-right text-body text-[var(--text-secondary)]">
      {level && (
        <>
          <span className="sr-only">from </span>
          {level.before}
          <span aria-hidden="true"> → </span>
          <span className="sr-only"> to </span>
          <span className="text-title font-semibold text-[var(--text-primary)]">{level.after}</span>
        </>
      )}
    </p>
  );
}

function Gap({ item }: { item: ApiShelfEvent }) {
  const gap = gapText(item);
  return gap ? (
    <p data-shelf-event-gap className="text-note text-[var(--text-muted)]">
      {gap}
    </p>
  ) : null;
}

const PhotosButton = ({ item, onPhotos }: { item: ApiShelfEvent; onPhotos: (e: ApiShelfEvent) => void }) => (
  <Button kind="words" aria-label={`Photos of ${item.sku_name}, ${clockOf(item)}`} onClick={() => onPhotos(item)} className={`self-center ${REACHED}`}>
    Photos
  </Button>
);

interface ChangeRowProps {
  fold: EventFold<ApiShelfEvent>;
  /** Older changes of this day are not loaded yet. */
  cut: boolean;
  picture: UnitPicture | undefined;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  unrated: boolean;
  onPhotos: (e: ApiShelfEvent) => void;
}

export function ChangeRow({ fold, cut, picture = unitPicture({}), showStore, unrated, onPhotos }: ChangeRowProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const item = fold.head;
  const times = timesText(fold, cut);
  return (
    <li data-event-fold className="border-b-[1.5px] border-[var(--steel)]">
      <article data-shelf-event={item.type} className={`${COLUMNS} min-h-[72px]`}>
        <span className="flex items-end justify-center pt-2">
          <Unit picture={picture} />
        </span>
        <div className="self-center">
          <Levels item={item} />
        </div>
        <div className="min-w-0 self-center py-2">
          <h4 className="line-clamp-3 text-body font-semibold text-[var(--text-primary)]">{item.sku_name}</h4>
          <p className="text-body text-[var(--text-secondary)]">
            {changeText(item)} · {clockOf(item)}
            {showStore && ` · ${item.store_name}`}
          </p>
          {times && (
            <p className="flex flex-wrap items-center gap-x-3 text-body max-md:-my-2 max-sm:gap-x-2 font-semibold text-[var(--text-primary)]">
              <span data-event-times>{times}</span>
              <Button kind="words" data-event-earlier aria-expanded={open} aria-controls={listId} onClick={() => setOpen((o) => !o)} className={REACHED}>
                {open ? "Hide earlier" : earlierText(fold.earlier.length)}
              </Button>
            </p>
          )}
          <Gap item={item} />
          {!unrated && item.badge && (
            <p data-reliability={item.badge} className="text-note text-[var(--text-muted)]">
              {reliabilityLine(item.badge)}
            </p>
          )}
        </div>
        <PhotosButton item={item} onPhotos={onPhotos} />
      </article>
      {open && (
        <ul id={listId} className="pb-2">
          {fold.earlier.map((e) => (
            <li key={changeId(e)} data-shelf-event={e.type} className={`${COLUMNS} min-h-9`}>
              <span />
              <div className="self-center">
                <Levels item={e} />
              </div>
              <div className="self-center">
                <p className="text-body text-[var(--text-secondary)]">
                  {changeText(e)} · {clockOf(e)}
                </p>
                <Gap item={e} />
              </div>
              <PhotosButton item={e} onPhotos={onPhotos} />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
