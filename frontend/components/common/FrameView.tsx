"use client";

// A shelf photo over the whole screen, with the outlines of what was counted in it: opens on the shelf, the button
// shows the whole photo. The Dashboard shows every product in its colour with a legend; a product's card its own units.

import React, { useId, useState } from "react";
import { Maximize2, ShieldCheck, X, ZoomIn } from "lucide-react";
import { count } from "@/lib/format";
import { timeText } from "@/lib/time";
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
  /** Name and count of every colour; without it the outlines are numbered. */
  legend?: boolean;
  onClose: () => void;
  /** Asks for a new link; the photo's own lives 15 minutes. */
  onRetry?: () => void;
}

const DARK_BUTTON =
  "inline-flex h-8 items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 text-note font-medium text-white transition-colors hover:bg-white/20 cursor-pointer max-md:h-10";

export function FrameView({ url, title, takenAt, now, facesBlurred, layers, legend = false, onClose, onRetry }: FrameViewProps) {
  const modal = useModal(onClose);
  const titleId = useId();
  const [whole, setWhole] = useState(false);
  const boxes = layers.flatMap((l) => l.boxes);
  const message = (text: React.ReactNode) => <div className="flex flex-col items-center gap-3 text-body text-white/80">{text}</div>;

  return (
    <dialog
      {...modal}
      data-frame-view
      aria-labelledby={titleId}
      className="dark m-0 h-dvh max-h-none w-screen max-w-none bg-black/90 p-0 text-white backdrop:bg-black/60"
    >
      <div className="flex h-full flex-col">
        <div className="flex items-center justify-between gap-3 border-b border-white/10 bg-[var(--canvas-bg)] px-5 py-2.5">
          <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-0.5 text-body">
            <h2 id={titleId} className="font-medium">
              {title}
            </h2>
            {takenAt && <span className="text-white/75">{timeText(takenAt, now)}</span>}
            {facesBlurred > 0 && (
              <span className="inline-flex items-center gap-1 text-note text-white/75">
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
              className="flex h-8 w-8 items-center justify-center rounded-full text-white/80 transition-colors hover:bg-white/10 hover:text-white cursor-pointer max-md:h-10 max-md:w-10"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {legend && (
          <ul data-frame-legend className="flex max-h-[30dvh] flex-wrap overflow-y-auto gap-x-4 gap-y-1 border-b border-white/10 bg-[var(--surface-elevated)] px-5 py-2 text-note">
            {layers.length === 0 && <li className="text-white/75">No product was counted in this photo.</li>}
            {layers.map((l) => (
              <li key={l.name} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 shrink-0 rounded-[2px]" style={{ backgroundColor: l.color }} />
                {l.name} × {l.boxes.length}
              </li>
            ))}
            {layers.length > 0 && (
              <li className="basis-full text-white/65">
                The page shows the middle of the last three photos, so a number there can differ from this photo.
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
