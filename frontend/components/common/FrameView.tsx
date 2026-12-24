"use client";

// A shelf photo over the whole screen, with the outlines of what was counted in it: opens on the shelf, the button
// shows the whole photo. The Dashboard shows every product in its colour with a legend; a product's card its own units.

import React, { useId, useState } from "react";
import { Maximize2, ShieldCheck, X, ZoomIn } from "lucide-react";
import { count } from "@/lib/format";
import { PHOTO_DIFFERS } from "@/lib/photo-days";
import { timeText } from "@/lib/time";
import { FOCUS } from "@/components/ui/Button";
import { useModal } from "@/components/ui/Dialog";
import { BoxedPhoto, type PhotoLayer } from "./BoxedPhoto";

interface FrameViewProps {
  url: string;
  /** "Shelf photo", or the product's name. */
  title: string;
  /** When the photo was taken; ISO in UTC+7. */
  takenAt: string | null;
  now: Date;
  facesBlurred: number;
  layers: PhotoLayer[];
  /** Name and count of every colour; without it a tag counts the outlines. */
  legend?: boolean;
  onClose: () => void;
  /** Asks for a new link; the photo's own lives 15 minutes. */
  onRetry?: () => void;
}

const DARK_BUTTON = `inline-flex h-8 items-center gap-1.5 rounded-[3px] border border-[var(--field)] bg-[var(--surface-pill)] px-3 text-body font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer max-md:h-10 ${FOCUS}`;

export function FrameView({ url, title, takenAt, now, facesBlurred, layers, legend = false, onClose, onRetry }: FrameViewProps) {
  const modal = useModal(onClose);
  const titleId = useId();
  const [whole, setWhole] = useState(false);
  const boxes = layers.flatMap((l) => l.boxes);
  const message = (text: React.ReactNode) => <div className="flex flex-col items-center gap-3 text-body text-[var(--text-secondary)]">{text}</div>;

  return (
    <dialog
      {...modal}
      data-frame-view
      aria-labelledby={titleId}
      className="dark m-0 h-dvh max-h-none w-screen max-w-none bg-[var(--canvas-bg)] p-0 text-[var(--text-primary)] backdrop:bg-black/60"
    >
      <div className="flex h-full flex-col">
        <div className="flex items-center justify-between gap-3 border-b-[1.5px] border-[var(--steel)] px-5 py-2.5 max-sm:px-4">
          <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-0.5 text-body">
            <h2 id={titleId} className="font-semibold">
              {title}
            </h2>
            {takenAt && <span className="text-[var(--text-secondary)]">{timeText(takenAt, now)}</span>}
            {facesBlurred > 0 && (
              <span className="inline-flex items-center gap-1 text-note text-[var(--text-secondary)]">
                <ShieldCheck className="h-3.5 w-3.5" />
                Faces blurred by software: {facesBlurred}
              </span>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button type="button" onClick={() => setWhole((w) => !w)} className={DARK_BUTTON}>
              {whole ? <ZoomIn className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              {whole ? "Close-up" : "Whole photo"}
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close photo"
              className={`flex h-8 w-8 items-center justify-center rounded-[3px] text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer max-md:h-10 max-md:w-10 ${FOCUS}`}
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {legend && (
          <ul data-frame-legend className="flex max-h-[30dvh] flex-wrap overflow-y-auto gap-x-4 gap-y-1 border-b-[1.5px] border-[var(--steel)] bg-[var(--surface-elevated)] px-5 py-2 text-note max-sm:px-4">
            {layers.length === 0 && <li className="text-[var(--text-secondary)]">No product was counted in this photo.</li>}
            {layers.map((l) => (
              <li key={l.name} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 shrink-0 rounded-[2px]" style={{ backgroundColor: l.color ?? "var(--mark)" }} />
                {l.name} × {l.boxes.length}
              </li>
            ))}
            {layers.length > 0 && (
              <li className="basis-full text-[var(--text-muted)]">
                {PHOTO_DIFFERS}
              </li>
            )}
          </ul>
        )}

        <div className="flex min-h-0 flex-1 items-center justify-center p-3">
          <BoxedPhoto
            url={url}
            label={`${title}, ${count(boxes.length, "unit")} outlined`}
            layers={layers}
            focus={whole ? [] : boxes}
            close={!legend}
            numbered={!legend}
            className="h-full w-full"
            loading={message("Loading the photo…")}
            failed={message(
              <>
                The photo could not be loaded.
                {onRetry && (
                  <button type="button" onClick={onRetry} className={DARK_BUTTON}>
                    Try again
                  </button>
                )}
              </>
            )}
          />
        </div>
      </div>
    </dialog>
  );
}
