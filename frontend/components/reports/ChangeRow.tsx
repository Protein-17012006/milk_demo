"use client";

// The changes of the shelf as the windows list them. One product of a day is one row: how often each kind came, and a press
// unfolds every time of it. One change alone is a row with its numbers and its photos. The day stands above, so a line
// says only the hour.

import React, { useId, useState } from "react";
import { ChevronDown } from "lucide-react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeWords, kindsText, type ProductDay } from "@/lib/change-words";
import { levels } from "@/lib/changes";
import { clockOf } from "@/lib/photo-days";
import { unitPicture, type UnitPicture } from "@/lib/unit-picture";
import { Unit } from "@/components/common/ShelfParts";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";

/** Then the list says it once, and the changes leave their Reliability line out. */
export const allUnrated = (items: ApiShelfEvent[]): boolean => items.length > 0 && items.every((e) => e.badge === "insufficient");

/** "3 → 2": the number before and after a change. */
function Levels({ item }: { item: ApiShelfEvent }) {
  const level = levels(item);
  if (!level) return null;
  return (
    <span className="whitespace-nowrap tabular-nums text-[var(--text-secondary)]">
      <span className="sr-only">from </span>
      {level.before}
      <span aria-hidden="true"> → </span>
      <span className="sr-only"> to </span>
      <span className="font-semibold text-[var(--text-primary)]">{level.after}</span>
    </span>
  );
}

const PhotosButton = ({ item, onPhotos }: { item: ApiShelfEvent; onPhotos: (e: ApiShelfEvent) => void }) => (
  <Button kind="words" aria-label={`Photos of ${item.sku_name}, ${clockOf(item)}`} onClick={() => onPhotos(item)}>
    Photos
  </Button>
);

/** Every change of one product and day, newest first: the hour, the two numbers, what it was, its photos. */
export function ChangeLines({ items, onPhotos }: { items: ApiShelfEvent[]; onPhotos: (e: ApiShelfEvent) => void }) {
  return (
    <ul>
      {items.map((e) => (
        <li key={changeId(e)} data-shelf-event={e.type} className="grid min-h-9 grid-cols-[44px_52px_minmax(0,1fr)_auto] items-center gap-x-2 text-body">
          <span className="tabular-nums text-[var(--text-secondary)]">{clockOf(e)}</span>
          <Levels item={e} />
          <span className="col-start-3 py-1">{changeWords(e)}</span>
          <PhotosButton item={e} onPhotos={onPhotos} />
        </li>
      ))}
    </ul>
  );
}

interface ChangeRowProps {
  of: ProductDay<ApiShelfEvent>;
  /** Older changes of this day are not read yet. */
  partly: boolean;
  picture: UnitPicture | undefined;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  onPhotos: (e: ApiShelfEvent) => void;
}

export function ChangeRow({ of: { items }, partly, picture = unitPicture({}), showStore, onPhotos }: ChangeRowProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const item = items[0];
  const alone = items.length === 1 && !partly;
  const row = "grid w-full min-h-[60px] grid-cols-[22px_minmax(0,1fr)_auto] items-center gap-x-3 text-left text-body [--mm:0.23px]";
  const body = (
    <>
      <span className="flex justify-center self-end">
        <Unit picture={picture} />
      </span>
      <span className="min-w-0 py-1.5">
        <span className="line-clamp-3 font-semibold text-[var(--text-primary)]">{item.sku_name}</span>
        <span data-day-kinds className="block text-[var(--text-secondary)]">
          {kindsText(items, partly)}
          {alone && ` ${clockOf(item)}`}
          {alone && (
            <span className="ml-3">
              <Levels item={item} />
            </span>
          )}
          {showStore && ` · ${item.store_name}`}
        </span>
      </span>
    </>
  );
  return (
    <li data-product-day={item.sku_name} className="border-b-[1.5px] border-[var(--steel)]">
      {alone ? (
        <div data-shelf-event={item.type} className={row}>
          {body}
          <PhotosButton item={item} onPhotos={onPhotos} />
        </div>
      ) : (
        <>
          <button type="button" aria-expanded={open} aria-controls={listId} onClick={() => setOpen((o) => !o)} className={`cursor-pointer hover:bg-[var(--surface-subtle)] ${row} ${FOCUS_INSIDE}`}>
            {body}
            <ChevronDown aria-hidden="true" className={`mr-1 h-4 w-4 text-[var(--text-secondary)] transition-transform ${open ? "rotate-180" : ""}`} />
          </button>
          <div id={listId} hidden={!open} className="pb-2 pl-[34px]">
            {open && <ChangeLines items={items} onPhotos={onPhotos} />}
          </div>
        </>
      )}
    </li>
  );
}
