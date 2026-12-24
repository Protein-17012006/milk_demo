"use client";

// One change beside the shelf: a unit of the product, the number before and after, and what happened when. Its name
// brings the product's bay into sight: beside the changes on a computer, in this very place on a phone.

import React from "react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeText, changeWord, earlierText, gapStartText, levels, type EventFold } from "@/lib/changes";
import { reliabilityLine } from "@/lib/reliability-ui";
import type { ShelfNowRow } from "@/lib/shelf-now";
import type { UnitPicture } from "@/lib/unit-picture";
import { FRAME_APART, pointing, type Pointed } from "@/components/common/pointing";
import { Unit } from "@/components/common/ShelfParts";
import { Button, FOCUS } from "@/components/ui/Button";
import { ShelfPeek } from "./Shelf";

interface ChangeLineProps {
  fold: EventFold<ApiShelfEvent>;
  /** The day was not read to its end: there may be earlier ones than are counted. */
  open: boolean;
  /** The number on the shelf, where it has moved on since this change. */
  since: number | null;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  /** Reliability is said here, because no bay on the shelf says it. */
  rated: boolean;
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

/** The scale of every unit in this column: a can is 44 px tall. */
const SCALE = "[--mm:0.191px]";

export function ChangeLine({ fold, open, since, showStore, rated, picture, bay, old, on, called, onPoint, onCall, onPhotos }: ChangeLineProps) {
  const item = fold.head;
  const gap = gapStartText(item);
  const more = earlierText(fold.earlier.length, open);
  const level = levels(item);
  return (
    <li
      data-event-fold
      data-change
      data-on={on || undefined}
      className={`relative border-b-[1.5px] border-[var(--steel)] ${FRAME_APART}`}
      {...pointing({ sku: item.sku_id, change: changeId(item) }, onPoint)}
    >
      <article data-shelf-event={item.type} className="grid min-h-[46px] grid-cols-[16px_46px_minmax(0,1fr)_auto] gap-x-2.5">
        <span className={`flex items-end pt-0.5 ${SCALE}`}>
          <Unit picture={picture} />
        </span>
        <p className="self-center whitespace-nowrap text-right text-body text-[var(--text-secondary)]">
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
        <div className="min-w-0 self-center py-[3px]">
          <h4 className="text-body font-semibold leading-[1.3] text-[var(--text-primary)]">
            {bay ? (
              <button type="button" aria-pressed={called} onClick={onCall} title="Show it on the shelf"
                // the whole change can be pressed, not only the name
                className={`cursor-pointer text-left before:absolute before:inset-0 ${FOCUS}`}>
                {item.sku_name}
              </button>
            ) : (
              item.sku_name
            )}
          </h4>
          <p className="text-note leading-[1.3] text-[var(--text-secondary)]">
            {level ? changeWord(item) : changeText(item)} · {item.at.slice(9, 11)}:{item.at.slice(11, 13)}
            {level && item.type === "RESTOCKED" && typeof item.duration_min === "number" && ` · after ${item.duration_min} min out of stock`}
            {showStore && ` · ${item.store_name}`}
            {more && (
              <span data-event-earlier>
                {" · "}
                <span className="whitespace-nowrap">{more}</span>
              </span>
            )}
            {since !== null && (
              <span data-units-since className="text-[var(--text-primary)]">
                {" · "}
                <span className="whitespace-nowrap">{old ? `last seen ${since}` : `now ${since}`}</span>
              </span>
            )}
          </p>
          {gap && (
            <p data-shelf-event-gap className="text-note leading-[1.3] text-[var(--text-muted)]">
              {gap}
            </p>
          )}
          {rated && item.badge && (
            <p data-reliability={item.badge} className="text-note leading-[1.3] text-[var(--text-muted)]">
              {reliabilityLine(item.badge)}
            </p>
          )}
        </div>
        <Button kind="words" aria-label={`Photos of ${item.sku_name}`} onClick={() => onPhotos(item)} className="relative self-center">
          Photos
        </Button>
      </article>
      {called && bay && <ShelfPeek row={bay} old={old} />}
    </li>
  );
}
