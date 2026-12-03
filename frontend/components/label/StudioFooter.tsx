"use client";

import React, { useState } from "react";
import { Kbd } from "./ProductPicker";

const SKIP_REASONS: { value: string; label: string }[] = [
  { value: "blurry", label: "Blurry frame" },
  { value: "blocked", label: "Shelf blocked (person, object)" },
  { value: "camera_moved", label: "Camera moved" },
  { value: "display_away", label: "Display not in view" },
  { value: "other", label: "Other" },
];

interface StudioFooterProps {
  /** What the big button does: "spots" goes to the missed step, "missed" saves, "saved" (a saved frame kept on screen
   * to read a message) goes on to the next frame, "saved-back" (the same in a look back) back to the person's frame. */
  step: "spots" | "missed" | "saved" | "saved-back";
  ready: boolean;
  busy: boolean;
  canSkip: boolean;
  skipping: boolean;
  onSkipping(on: boolean): void;
  onGo(): void;
  onSkip(reason: string, note: string): void;
  isAdmin: boolean;
  asKey: boolean;
  onAsKey(on: boolean): void;
  tally: { answers: number; boxes: number; frames: number };
  /** A finished frame opened from the day strip: no Skip; saving it goes back to the person's frame. */
  lookBack?: boolean;
}

/** The skip box: a reason and an optional note. The note is forgotten when the box closes. */
function SkipBox({ reason, onReason, busy, onSkip, onBack }: {
  reason: string;
  onReason(reason: string): void;
  busy: boolean;
  onSkip(reason: string, note: string): void;
  onBack(): void;
}) {
  const [note, setNote] = useState("");
  return (
    <div className="flex flex-col gap-2">
      <select aria-label="Skip reason" value={reason} onChange={(e) => onReason(e.target.value)}
        className="rounded-[6px] border border-black/15 px-2 py-1">
        {SKIP_REASONS.map((r) => (
          <option key={r.value} value={r.value}>
            {r.label}
          </option>
        ))}
      </select>
      <input aria-label="Skip note" value={note} onChange={(e) => setNote(e.target.value)}
        placeholder="Note (optional)" className="rounded-[6px] border border-black/15 px-2 py-1" />
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={() => onSkip(reason, note)}
          className="flex-1 cursor-pointer rounded-[8px] bg-[#111827] px-3 py-1.5 font-semibold text-white disabled:opacity-40">
          Skip this frame
        </button>
        <button type="button" onClick={onBack} className="cursor-pointer rounded-[8px] px-3 py-1.5 text-[#6B7280] hover:bg-black/5">
          Back
        </button>
      </div>
    </div>
  );
}

/** The bottom of the studio's right panel: the step button, Skip…, the admin's answer key box and the session tally. */
export function StudioFooter(props: StudioFooterProps) {
  const { step, ready, busy, skipping, isAdmin, tally } = props;
  const [reason, setReason] = useState("blocked"); // remembered from one frame to the next
  const saved = step === "saved" || step === "saved-back";
  const label =
    step === "spots"
      ? "Next: anything missed?"
      : step === "saved"
        ? "Next frame"
        : step === "saved-back"
          ? "Back to your frame"
          : busy
            ? "Saving…"
            : "Save frame";
  return (
    <div data-footer className="mt-auto flex flex-col gap-2 border-t border-[#E5E7EB] px-3.5 pb-3 pt-2.5">
      {skipping ? (
        <SkipBox reason={reason} onReason={setReason} busy={busy} onSkip={props.onSkip} onBack={() => props.onSkipping(false)} />
      ) : (
        <>
          <button
            type="button"
            data-go
            disabled={!ready}
            onClick={props.onGo}
            className="w-full cursor-pointer rounded-[9px] bg-[#EE730A] p-2.5 text-[14px] font-bold text-white disabled:cursor-not-allowed disabled:opacity-40"
          >
            {label}
            <span className="ml-2">
              <Kbd light>Enter</Kbd>
            </span>
          </button>
          <div className="flex items-center gap-3">
            {!props.lookBack && (
              <button type="button" data-skip disabled={!props.canSkip || busy} onClick={() => props.onSkipping(true)}
                className="shrink-0 cursor-pointer rounded-[8px] border border-black/15 px-3 py-1 text-[12.5px] font-medium hover:bg-black/5 disabled:opacity-40">
                Skip…
              </button>
            )}
            {isAdmin && !saved && (
              <label className="flex min-w-0 items-start gap-2 text-[12.5px] leading-snug">
                <input type="checkbox" data-answer-key checked={props.asKey} onChange={(e) => props.onAsKey(e.target.checked)}
                  className="mt-0.5 cursor-pointer" />
                Use as answer key (I checked every unit)
              </label>
            )}
          </div>
        </>
      )}
      <p data-session-tally className="text-center text-[12px] text-[#6B7280]">
        Today: <b className="text-[#111827]">{tally.answers}</b> {tally.answers === 1 ? "answer" : "answers"} from you
        cover <b className="text-[#111827]">{tally.boxes}</b> {tally.boxes === 1 ? "box" : "boxes"} on{" "}
        <b className="text-[#111827]">{tally.frames}</b> {tally.frames === 1 ? "frame" : "frames"}.
      </p>
    </div>
  );
}
