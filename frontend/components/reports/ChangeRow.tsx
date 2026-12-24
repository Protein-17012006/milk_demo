"use client";

// The changes of the shelf as the windows list them. One product of a day is one row: how often each kind came, and a press
// unfolds every time of it. One change alone is a row with its numbers and its photos. The day stands above, so a line
// says only the hour.

import React, { useId, useState } from "react";
import { ChevronDown } from "lucide-react";
import type { ApiShelfEvent } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeWords, kindsText, type ProductDay } from "@/lib/change-words";
import type { SeenAgain } from "@/lib/check-shelf";
import { levels } from "@/lib/changes";
import { clockOf } from "@/lib/photo-days";
import { ProductPicture } from "@/components/common/ProductRow";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";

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
  <Button size={32} aria-label={`Photos of ${item.sku_name}, ${clockOf(item)}`} onClick={() => onPhotos(item)}>
    Photos
  </Button>
);

interface ChangeLinesProps {
  items: ApiShelfEvent[];
  /** What the camera saw of the product after it had been counted out. */
  again: SeenAgain | null | undefined;
  onPhotos: (e: ApiShelfEvent) => void;
}

/** Every change of one product and day, newest first: the hour, the two numbers, what it was, its photos. */
export function ChangeLines({ items, again, onPhotos }: ChangeLinesProps) {
  return (
    <ul>
      {items.map((e) => (
        <li key={changeId(e)} data-shelf-event={e.type} className="grid min-h-9 max-md:py-0.5 grid-cols-[44px_52px_minmax(0,1fr)_auto] items-center gap-x-2 text-body">
          <span className="tabular-nums text-[var(--text-secondary)]">{clockOf(e)}</span>
          <Levels item={e} />
          <span className="col-start-3 py-1">{changeWords(e, again)}</span>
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
  imageUrl: string | null | undefined;
  again: SeenAgain | null | undefined;
  /** Said only where the list holds more than one store. */
  showStore: boolean;
  onPhotos: (e: ApiShelfEvent) => void;
}

export function ChangeRow({ of: { items }, partly, imageUrl, again, showStore, onPhotos }: ChangeRowProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const item = items[0];
  const alone = items.length === 1 && !partly;
  const row = "grid w-full min-h-[57px] grid-cols-[36px_minmax(0,1fr)_auto] items-center gap-x-3 py-1 text-left text-body";
  const body = (
    <>
      <ProductPicture imageUrl={imageUrl} />
      <span className="min-w-0 py-1.5">
        <span className="line-clamp-3 font-medium text-[var(--text-primary)]">{item.sku_name}</span>
        <span data-day-kinds className="block text-[var(--text-secondary)]">
          {kindsText(items, partly, again)}
          {alone && ` · ${clockOf(item)}`}
          {alone && levels(item) && (
            <>
              {" · "}
              <Levels item={item} />
            </>
          )}
          {showStore && ` · ${item.store_name}`}
        </span>
      </span>
    </>
  );
  return (
    <li data-product-day={item.sku_name} className="border-b border-[var(--border-subtle)] last:border-b-0">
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
          <div id={listId} hidden={!open} className="pb-2 pl-12">
            {open && <ChangeLines items={items} again={again} onPhotos={onPhotos} />}
          </div>
        </>
      )}
    </li>
  );
}
