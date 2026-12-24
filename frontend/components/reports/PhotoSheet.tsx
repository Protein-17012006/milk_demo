"use client";

// A camera photo on paper: a white margin, square corners, no shadow, its words on the paper under the picture. The two
// sheets of a change have one crop, so the one after can lie exactly over the one before.

import React from "react";
import { Maximize2 } from "lucide-react";
import type { Box } from "@/lib/frame-geometry";
import { BoxedPhoto, oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { FLAT } from "./ShelfParts";

/** The paper of the landing page's photos, dimmed at night, and its ink. */
const PAPER = "bg-[#fcfbf7] text-[#17222c] dark:bg-[#cdd6e1]";

export interface PhotoSide {
  title: "Before" | "After";
  /** The words on the paper: "After 15:15, 18 Dec". */
  words: string;
  /** undefined: not known yet; null: the photo is no longer kept. */
  url: string | null | undefined;
  boxes: Box[];
  /** Where units stand in the other photo, when none was counted here. */
  gone: Box[];
}

interface PhotoSheetProps {
  side: PhotoSide;
  /** When the links were read, in ms. */
  linkAt: number | undefined;
  product: string;
  focus: Box[];
  /** Laid over the picture: the other photo, while the two are compared. */
  over: PhotoSide | null;
  /** This sheet lies over the other one, so its own place is empty. */
  away: boolean;
  /** Neither photo is kept: the two sheets need no more room than their words. */
  empty: boolean;
  onOpen: () => void;
  onRetry: () => void;
  busy: boolean;
}

export function PhotoSheet({ side, linkAt, product, focus, over, away, empty, onOpen, onRetry, busy }: PhotoSheetProps) {
  // around the units there is room for a picture that stands higher; a whole frame keeps its own shape
  const wide = focus.length === 0;
  const shape = wide ? "aspect-video" : "aspect-[4/3] max-sm:aspect-[3/2]";
  const here = typeof usePhoto(side.url, linkAt) === "object";
  const picture = (of: PhotoSide) =>
    of.url && (
      <BoxedPhoto
        url={of.url}
        linkAt={linkAt}
        label={`${of.title}: ${product} on the shelf, ${of.boxes.length} outlined`}
        layers={oneLayer(product, of.boxes)}
        focus={focus}
        fill
        numbered
        gone={of.gone}
        className="h-full w-full"
        loading={<Skeleton className="h-full w-full rounded-none!" />}
        failed={
          <div className="relative z-10 flex h-full items-center bg-[var(--surface-elevated)] p-3 text-[var(--text-primary)]">
            <LoadFailed what="The photo" onRetry={onRetry} busy={busy} className={`w-full ${FLAT}`} />
          </div>
        }
      />
    );
  const words = over?.words ?? side.words;

  if (side.url === null)
    return (
      <figure data-photo-sheet={side.title} className="flex flex-col border-[1.5px] border-[var(--steel)] text-[var(--text-secondary)]">
        <div className={`flex items-center justify-center px-3 text-center text-body ${empty ? "min-h-32 max-sm:min-h-20" : shape}`}>Photo no longer kept</div>
        <figcaption className="flex h-10 items-center px-3 text-body font-semibold">{side.words}</figcaption>
      </figure>
    );
  return (
    <div className={`relative border-[1.5px] ${away ? "border-[var(--steel)]" : "border-transparent"}`}>
      {away && <p className="absolute inset-0 flex items-center justify-center px-6 text-center text-body text-[var(--text-secondary)]">It lies over the photo before.</p>}
      <figure
        data-photo-sheet={side.title}
        className={`relative -m-[1.5px] border-[1.5px] border-[var(--steel)] p-2.5 pb-0 max-sm:p-2 max-sm:pb-0 has-[[data-photo-open]:focus-visible]:outline-2 has-[[data-photo-open]:focus-visible]:outline-offset-2 has-[[data-photo-open]:focus-visible]:outline-[var(--focus)] ${PAPER} ${away ? "invisible" : ""}`}
      >
        <div className={`relative overflow-hidden ${shape}`}>
          {side.url === undefined ? <Skeleton className="h-full w-full rounded-none!" /> : picture(side)}
          {over && <div className="absolute inset-0">{picture(over)}</div>}
        </div>
        <figcaption className="flex h-10 max-sm:h-8 items-center justify-between gap-3 text-body font-semibold">
          <span data-photo-words>{words}</span>
          {here && <Maximize2 aria-hidden="true" className="h-4 w-4 text-[#46545d]" strokeWidth={1.8} />}
        </figcaption>
        {here && (
          <button
            type="button"
            data-photo-open
            aria-label={`${side.title}: open the photo large`}
            title="Open the photo large"
            onClick={onOpen}
            className="absolute inset-0 cursor-zoom-in outline-none"
          />
        )}
      </figure>
    </div>
  );
}
