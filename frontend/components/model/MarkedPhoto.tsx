"use client";

// A shelf photo of the Model page, whole or cut around some places, with its marks (white dot: right; orange ring:
// missed; solid orange: called something else; grey: too hidden or not judged) or with thin white boxes.

import React from "react";
import { usePhoto } from "@/components/common/BoxedPhoto";
import { Skeleton } from "@/components/ui/Skeleton";
import { FOCUS } from "@/components/ui/Button";
import type { Box } from "@/lib/frame-geometry";
import { cropRegion, inCrop, markText, nearestMark, type Mark, type Spot } from "@/lib/model-picture";

interface MarkedPhotoProps {
  url: string | null;
  /** Read aloud in place of the picture. */
  alt: string;
  marks?: Mark[];
  /** Boxes in frame pixels, drawn white and thin, with no name. */
  boxes?: Box[];
  /** Cut around these frame points; the whole photo without them. */
  around?: Spot[];
  /** With around: the least width of the part in frame pixels, and its width over its height. */
  size?: number;
  ratio?: number;
  /** For the marks' words. */
  names?: Record<string, string>;
  /** The marks become buttons; index is into `marks`. A press picks the nearest mark within reach. */
  onPick?: (index: number) => void;
  /** The mark that is being looked at. */
  picked?: number | null;
  className?: string;
}

/** How far from a mark a press still picks it, in screen pixels. */
const REACH = 44;

/** The word of a mark for checks (data-model-mark); too hidden to name counts as not judged. */
const HOOKS: Record<Mark["result"], string> = { right: "right", missed: "missed", wrong_name: "wrong", hidden: "not_judged", not_judged: "not_judged" };

const DOTS: Record<Mark["result"], string> = {
  right: "h-2 w-2 rounded-full bg-white shadow-[0_0_0_1px_rgba(0,0,0,0.6)]",
  missed: "h-4 w-4 rounded-full border-[2.5px] border-[var(--mark)] shadow-[0_0_0_1px_rgba(0,0,0,0.6)]",
  wrong_name: "h-3 w-3 bg-[var(--mark)] shadow-[0_0_0_1.5px_rgba(0,0,0,0.6)]",
  hidden: "h-2.5 w-2.5 rounded-full bg-[#a1a1aa] shadow-[0_0_0_1px_rgba(0,0,0,0.6)]",
  not_judged: "h-2.5 w-2.5 rounded-full bg-[#a1a1aa] shadow-[0_0_0_1px_rgba(0,0,0,0.6)]",
};

function Words({ children, className }: { children: React.ReactNode; className: string }) {
  return (
    <div data-model-no-photo className={`flex min-h-24 items-center justify-center rounded-lg border border-dashed border-[var(--border-strong)] px-3 py-4 text-center text-note text-[var(--text-muted)] ${className}`}>
      {children}
    </div>
  );
}

export function MarkedPhoto({ url, alt, marks = [], boxes = [], around, size, ratio, names = {}, onPick, picked = null, className = "" }: MarkedPhotoProps) {
  const photo = usePhoto(url);
  if (!url) return <Words className={className}>This photo is not available.</Words>;
  if (photo === "loading") return <Skeleton className={`aspect-[4/3] w-full ${className}`} />;
  if (photo === "failed") return <Words className={className}>This photo could not be loaded.</Words>;
  const crop = cropRegion(around, photo, { size, ratio });
  const shown = marks.map((mark, index) => ({ mark, index })).filter(({ mark }) => inCrop(mark, crop));
  const place = (m: Spot) => ({ left: `${((m.x - crop.x) / crop.w) * 100}%`, top: `${((m.y - crop.y) / crop.h) * 100}%` });
  const press = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!onPick) return;
    const box = e.currentTarget.getBoundingClientRect();
    const scale = box.width / crop.w;
    const spots = shown.map(({ mark }) => ({ x: (mark.x - crop.x) * scale, y: (mark.y - crop.y) * scale }));
    const near = nearestMark(spots, { x: e.clientX - box.left, y: e.clientY - box.top }, REACH);
    if (near !== null) onPick(shown[near].index);
  };
  return (
    <div
      onClick={press}
      data-model-photo
      className={`relative w-full overflow-hidden rounded-lg bg-[var(--photo-bg)] ${onPick ? "cursor-pointer" : ""} ${className}`}
      style={{ aspectRatio: `${crop.w} / ${crop.h}` }}
    >
      <svg viewBox={`${crop.x} ${crop.y} ${crop.w} ${crop.h}`} className="absolute inset-0 block h-full w-full" role="img" aria-label={alt}>
        <image href={photo.url} x={0} y={0} width={photo.w} height={photo.h} />
        {boxes.map(([x, y, w, h], i) => (
          <rect key={i} data-box x={x} y={y} width={w} height={h} fill="none" stroke="#ffffff" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      {shown.map(({ mark, index }) => {
        const dot = <span aria-hidden="true" className={`block ${DOTS[mark.result]} ${picked === index ? "scale-150" : ""}`} />;
        const where = "absolute flex h-6 w-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center";
        if (!onPick)
          return (
            <span key={index} data-model-mark={HOOKS[mark.result]} className={where} style={place(mark)}>
              {dot}
            </span>
          );
        return (
          <button
            key={index}
            type="button"
            data-model-mark={HOOKS[mark.result]}
            aria-label={markText(mark, names)}
            title={markText(mark, names)}
            aria-pressed={picked === index}
            // a press with a pointer goes to the photo, which picks the nearest mark; the keyboard picks this one
            onClick={(e) => {
              if (e.detail !== 0) return;
              e.stopPropagation();
              onPick(index);
            }}
            className={`${where} rounded-full ${FOCUS}`}
            style={place(mark)}
          >
            {dot}
          </button>
        );
      })}
    </div>
  );
}
