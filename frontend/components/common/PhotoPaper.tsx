// A photo of the camera in its rounded frame, and under it when it was taken and how many units are outlined in it. That
// number stands here and not on the picture, where it hid the very pack somebody has to look at. Pressed anywhere, the
// photo opens large.

import React from "react";
import { Maximize2 } from "lucide-react";
import { IN_PHOTO } from "@/lib/photo-days";

interface PhotoPaperProps {
  /** For checks: becomes data-photo-sheet. */
  name: string;
  /** "After 15:15", "16:35, 18 Dec". */
  words: string;
  /** Units outlined in the photo; null where that is not known, or no photo is there. */
  units: number | null;
  /** The shape of the picture's place. */
  shape: string;
  /** What the button that opens it is called. Left out while there is no photo to open. */
  open?: { label: string; act: () => void };
  className?: string;
  children: React.ReactNode;
}

export function PhotoPaper({ name, words, units, shape, open, className = "", children }: PhotoPaperProps) {
  return (
    <figure
      data-photo-sheet={name}
      className={`relative overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] text-[var(--text-primary)] has-[[data-photo-open]:focus-visible]:outline-2 has-[[data-photo-open]:focus-visible]:outline-offset-2 has-[[data-photo-open]:focus-visible]:outline-[var(--focus)] ${className}`}
    >
      <div className={`relative overflow-hidden ${shape}`}>{children}</div>
      <figcaption className="flex min-h-10 items-center gap-x-3 px-3 py-1.5 text-body font-medium">
        <span data-photo-words>{words}</span>
        {units !== null && (
          <span data-photo-units={units} className="ml-auto whitespace-nowrap font-normal text-[var(--text-secondary)]">
            {IN_PHOTO}{" "}
            <span className={`ml-0.5 inline-block min-w-6 rounded-full px-2 text-center font-semibold leading-6 ${units === 0 ? "bg-[var(--danger-bg)] text-[var(--danger-text)]" : "bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]"}`}>{units}</span>
          </span>
        )}
        {open && <Maximize2 aria-hidden="true" className={`h-4 w-4 shrink-0 text-[var(--text-muted)] ${units === null ? "ml-auto" : ""}`} strokeWidth={1.8} />}
      </figcaption>
      {open && (
        <button type="button" data-photo-open aria-label={open.label} title="Open the photo large" onClick={open.act} className="absolute inset-0 cursor-zoom-in outline-none" />
      )}
    </figure>
  );
}
