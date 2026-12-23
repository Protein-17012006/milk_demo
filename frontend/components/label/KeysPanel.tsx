"use client";

import React from "react";
import { Kbd } from "./ProductPicker";

/** The label studio's keys, opened from its top bar. The keys of kept answers show only where an answer can be kept. */
export function KeysPanel({ ref, keeping }: { ref: React.Ref<HTMLDivElement>; keeping: boolean }) {
  return (
    <div
      ref={ref}
      data-keys-panel
      className="absolute right-4 top-[46px] z-[70] w-[380px] rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-3.5 text-[12.5px] leading-[1.9] text-[var(--text-secondary)] shadow-lg"
    >
      <h4 className="mb-1.5 text-[13.5px] font-medium text-[var(--text-primary)]">Keys</h4>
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
      <Kbd>Esc</Kbd> cancel a mark; with nothing to cancel, back to your frame from a frame opened on the day strip,
      else close the studio
    </div>
  );
}
