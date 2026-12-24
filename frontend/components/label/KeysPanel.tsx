"use client";

import React from "react";
import { Kbd } from "./ProductPicker";

interface KeysPanelProps {
  ref: React.Ref<HTMLDivElement>;
  /** The keys of kept answers show only where an answer can be kept. */
  keeping: boolean;
  /** Answers are kept within the day: a word on what is asked. */
  sameDay: boolean;
  /** It opened by itself: it stands over the picture, left of the side panel so the first choices stay in sight, on the
   * side away from the asked box (lib freeSide). null when it was asked for: it stands under its button. */
  beside: { side: "left" | "right"; room: number } | null;
}

/** How to label, and the label studio's keys: opened from its top bar, and by itself at the first labelling on a
 * computer. */
export function KeysPanel({ ref, keeping, sameDay, beside }: KeysPanelProps) {
  const place = !beside ? "right-4 w-[380px]" : beside.side === "left" ? "left-3" : "right-[404px]";
  // narrower where the room beside the box is less, down to 280 px (392 is the side panel)
  const width = beside ? { width: `clamp(280px, calc((100vw - 392px) * ${beside.room} - 24px), 380px)` } : undefined;
  return (
    <div
      ref={ref}
      data-keys-panel
      className={`absolute top-[46px] z-[70] rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-3.5 text-body leading-[1.9] text-[var(--text-secondary)] shadow-lg ${place}`}
      style={width}
    >
      <h4 className="mb-1.5 font-medium text-[var(--text-primary)]">Keys</h4>
      <p className="mb-2 leading-normal text-[var(--text-primary)]">
        Name each box, then click every unit that has no box, then press Enter to save.
        {sameDay && " A unit you answered today keeps its answer while it stands at the same place and looks the same."}
      </p>
      <Kbd>Q</Kbd> <Kbd>W</Kbd> <Kbd>E</Kbd> <Kbd>R</Kbd> <Kbd>T</Kbd> … say what the unit is (its look-alikes, in order)
      <br />
      <Kbd>1</Kbd> the model&apos;s name is right (when it shows one)
      <br />
      <Kbd>3</Kbd> not our product · <Kbd>4</Kbd> can&apos;t tell
      <br />
      {keeping && (
        <>
          no box here now: <Kbd>1</Kbd> still there · <Kbd>2</Kbd> gone · <Kbd>3</Kbd> something else
          <br />
        </>
      )}
      <Kbd>←</Kbd> <Kbd>→</Kbd> previous / next spot
      <br />
      <Kbd>Enter</Kbd> next step, then save the frame
      <br />
      <Kbd>Z</Kbd> or <Kbd>Ctrl</Kbd>+<Kbd>Z</Kbd> undo
      {keeping && (
        <>
          {" "}
          · <Kbd>K</Kbd> keep the earlier answer after a check
        </>
      )}
      <br />
      <Kbd>F</Kbd> fit the shelf · <Kbd>H</Kbd> hide boxes
      <br />
      Scroll to zoom, drag to move
      <br />
      <Kbd>Esc</Kbd> cancel a mark; with nothing to cancel, back to your frame from a frame opened on the day strip,
      else close the studio
    </div>
  );
}
