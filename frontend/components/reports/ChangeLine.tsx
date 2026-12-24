"use client";

// One change beside the shelf: a unit of the product, the number before and after, and what happened when. Its name
// brings the product's bay into sight: beside the changes on a computer, in this very place on a phone.

import React from "react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeText, changeTime, earlierText, gapText, levels, type EventFold } from "@/lib/changes";
import { reliabilityLine } from "@/lib/reliability-ui";
import type { ShelfNowRow } from "@/lib/shelf-now";
import type { UnitPicture } from "@/lib/unit-picture";
import { FOCUS } from "@/components/ui/Button";
import { FRAME, pointing, type Pointed } from "./pointing";
import { ShelfPeek } from "./Shelf";
import { Unit, WORDS } from "./ShelfParts";

interface ChangeLineProps {
  fold: EventFold<ApiShelfEvent>;
  now: Date;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  unrated: boolean;
  picture: UnitPicture;
  /** The product's bay; null when it is not on the shelf plan. */
  bay: ShelfNowRow | null;
  old: boolean;
  on: boolean;
  /** Its name was pressed: the bay stays outlined. */
  called: boolean;
  onPoint: (to: Pointed | null) => void;
  onCall: () => void;
  onPhotos: (e: ApiShelfEvent) => void;
}

export function ChangeLine({ fold, now, showStore, unrated, picture, bay, old, on, called, onPoint, onCall, onPhotos }: ChangeLineProps) {
  const item = fold.head;
  const gap = gapText(item);
  const more = earlierText(fold.earlier.length);
  const level = levels(item);
  return (
    <li
      data-event-fold
      data-on={on || undefined}
      className={`relative border-b-[1.5px] border-[var(--steel)] ${FRAME}`}
      {...pointing({ sku: item.sku_id, change: changeId(item) }, onPoint)}
    >
      <article data-shelf-event={item.type} className="grid min-h-[var(--row)] grid-cols-[calc(75*var(--mm))_52px_minmax(0,1fr)_auto] gap-x-3">
        <span className="flex items-end pt-2">
          <Unit picture={picture} />
        </span>
        <p className="self-center whitespace-nowrap text-right text-title text-[var(--text-secondary)]">
          {level && (
            <>
              <span className="sr-only">from </span>
              {level.before}
              <span aria-hidden="true"> → </span>
              <span className="sr-only"> to </span>
              <span className="text-number font-semibold text-[var(--text-primary)]">{level.after}</span>
            </>
          )}
        </p>
        <div className="min-w-0 self-center py-2">
          <h3 className="text-body font-semibold text-[var(--text-primary)]">
            {bay ? (
              <button type="button" aria-pressed={called} onClick={onCall} title="Show it on the shelf"
                // the whole change can be pressed, not only the name
                className={`cursor-pointer text-left before:absolute before:inset-0 ${FOCUS}`}>
                {item.sku_name}
              </button>
            ) : (
              item.sku_name
            )}
          </h3>
          <p className="text-note text-[var(--text-secondary)]">
            {changeText(item)} · <span className="whitespace-nowrap">{changeTime(item, now)}</span>
            {showStore && ` · ${item.store_name}`}
            {more && (
              <span data-event-earlier>
                {" · "}
                <span className="whitespace-nowrap">{more}</span>
              </span>
            )}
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
        <button type="button" aria-label={`Photos of ${item.sku_name}`} onClick={() => onPhotos(item)} className={`relative self-center ${WORDS}`}>
          Photos
        </button>
      </article>
      {called && bay && <ShelfPeek row={bay} old={old} />}
    </li>
  );
}
