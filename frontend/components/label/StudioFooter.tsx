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
      <select
        aria-label="Skip reason"
        value={reason}
        onChange={(e) => onReason(e.target.value)}
        className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13px] text-[var(--text-primary)] focus:border-[var(--text-muted)] focus:outline-none"
      >
        {SKIP_REASONS.map((r) => (
          <option key={r.value} value={r.value}>
            {r.label}
          </option>
        ))}
      </select>
      <input
        aria-label="Skip note"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Note (optional)"
        className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--text-muted)] focus:outline-none"
      />
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => onSkip(reason, note)}
          className="inline-flex h-9 flex-1 cursor-pointer items-center justify-center rounded-full bg-[var(--text-primary)] px-4 text-[13px] font-medium text-[var(--canvas-bg)] transition-opacity hover:opacity-90 disabled:opacity-40"
        >
          Skip this frame
        </button>
        <button
          type="button"
          onClick={onBack}
          className="inline-flex h-9 cursor-pointer items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3.5 text-[13px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)]"
        >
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
    <div data-footer className="mt-auto flex flex-col gap-2.5 border-t border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-3.5 pb-3 pt-3">
      {skipping ? (
        <SkipBox reason={reason} onReason={setReason} busy={busy} onSkip={props.onSkip} onBack={() => props.onSkipping(false)} />
      ) : (
        <>
          <button
            type="button"
            data-go
            disabled={!ready}
            onClick={props.onGo}
            className="inline-flex h-10 w-full cursor-pointer items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13.5px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] disabled:cursor-not-allowed disabled:opacity-45"
          >
            {label}
            <span className="ml-1">
              <Kbd light>Enter</Kbd>
            </span>
          </button>
          <div className="flex items-center gap-3">
            {!props.lookBack && (
              <button
                type="button"
                data-skip
                disabled={!props.canSkip || busy}
                onClick={() => props.onSkipping(true)}
                className="inline-flex h-8 shrink-0 cursor-pointer items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] disabled:opacity-40"
              >
                Skip…
              </button>
            )}
            {isAdmin && !saved && (
              <label className="flex min-w-0 items-start gap-2 text-[12.5px] leading-snug text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  data-answer-key
                  checked={props.asKey}
                  onChange={(e) => props.onAsKey(e.target.checked)}
                  className="mt-0.5 cursor-pointer accent-[var(--cta-bg)]"
                />
                Use as answer key (I checked every unit)
              </label>
            )}
          </div>
        </>
      )}
      <p data-session-tally className="text-center text-[12px] tabular-nums text-[var(--text-muted)]">
        Today: <b className="font-semibold text-[var(--text-primary)]">{tally.answers}</b>{" "}
        {tally.answers === 1 ? "answer" : "answers"} from you cover{" "}
        <b className="font-semibold text-[var(--text-primary)]">{tally.boxes}</b> {tally.boxes === 1 ? "box" : "boxes"} on{" "}
        <b className="font-semibold text-[var(--text-primary)]">{tally.frames}</b> {tally.frames === 1 ? "frame" : "frames"}.
      </p>
    </div>
  );
}
