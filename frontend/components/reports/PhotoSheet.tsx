"use client";

// One of the two photos of a change in its frame. The two have one crop, so the one after can lie exactly over the
// one before.

import React from "react";
import type { Box } from "@/lib/frame-geometry";
import { BoxedPhoto, oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { PhotoPaper } from "@/components/common/PhotoPaper";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";

export interface PhotoSide {
  title: "Before" | "After";
  /** The words on the paper: "After 15:15, 18 Dec". */
  words: string;
  /** undefined: not known yet; null: the photo is no longer kept. */
  url: string | null | undefined;
  boxes: Box[];
  /** How many units the photo shows is known. */
  counted: boolean;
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
  const shape = wide ? "aspect-video" : "aspect-[4/3] max-sm:aspect-video";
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
        gone={of.gone}
        className="h-full w-full"
        loading={<Skeleton className="h-full w-full" />}
        failed={
          <div className="relative z-10 flex h-full items-center bg-[var(--surface-elevated)] p-3 text-[var(--text-primary)]">
            <LoadFailed what="The photo" onRetry={onRetry} busy={busy} className="w-full" />
          </div>
        }
      />
    );
  const top = over ?? side;

  if (side.url === null)
    return (
      <figure data-photo-sheet={side.title} className="flex flex-col rounded-xl border border-[var(--border-subtle)] text-[var(--text-secondary)]">
        <div className={`flex items-center justify-center px-3 text-center text-body ${empty ? "min-h-32 max-sm:min-h-20" : shape}`}>Photo no longer kept</div>
        <figcaption className="flex h-10 items-center px-3 text-body font-medium">{side.words}</figcaption>
      </figure>
    );
  return (
    <div className={`relative rounded-xl border ${away ? "border-[var(--border-subtle)]" : "border-transparent"}`}>
      {away && <p className="absolute inset-0 flex items-center justify-center px-6 text-center text-body text-[var(--text-secondary)]">It lies over the photo before.</p>}
      <PhotoPaper
        name={side.title}
        words={top.words}
        units={here && top.counted ? top.boxes.length : null}
        shape={shape}
        open={here ? { label: `${side.title}: open the photo large`, act: onOpen } : undefined}
        className={`-m-px ${away ? "invisible" : ""}`}
      >
        {side.url === undefined ? <Skeleton className="h-full w-full" /> : picture(side)}
        {over && <div className="absolute inset-0">{picture(over)}</div>}
      </PhotoPaper>
    </div>
  );
}
