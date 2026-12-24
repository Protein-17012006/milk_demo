"use client";

import React, { useState } from "react";
import { Button, FOCUS } from "@/components/ui/Button";
import { Select, TextField } from "@/components/ui/Field";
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
    <div data-skip-box className="flex flex-col gap-2">
      <Select label="Skip reason" aria-label="Skip reason" options={SKIP_REASONS} value={reason} onChange={onReason} />
      <TextField
        label="Skip note"
        hideLabel
        aria-label="Skip note"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Note (optional)"
      />
      <div className="flex gap-2">
        <Button className="flex-1" disabled={busy} onClick={() => onSkip(reason, note)}>
          Skip this frame
        </Button>
        <Button onClick={onBack}>Back</Button>
      </div>
    </div>
  );
}

/** The bottom of the studio's right panel: the step button, Skip… and the admin's answer key box. */
export function StudioFooter(props: StudioFooterProps) {
  const { step, ready, busy, skipping, isAdmin } = props;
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
          <Button
            kind="main"
            block
            data-go
            disabled={!ready}
            onClick={props.onGo}
            // gone until it can be pressed: the close-up above has its room while the spots are answered
            className={step === "spots" && !ready ? "hidden!" : ""}
          >
            {label}
            <Kbd light>Enter</Kbd>
          </Button>
          <div className="flex items-center gap-3">
            {!props.lookBack && (
              <Button size={32} data-skip disabled={!props.canSkip || busy} onClick={() => props.onSkipping(true)}>
                Skip…
              </Button>
            )}
            {isAdmin && !saved && (
              <label className="flex min-w-0 items-start gap-2 text-body leading-snug text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  data-answer-key
                  checked={props.asKey}
                  onChange={(e) => props.onAsKey(e.target.checked)}
                  className={`mt-0.5 cursor-pointer accent-[var(--text-primary)] ${FOCUS}`}
                />
                Use as answer key (I checked every unit)
              </label>
            )}
          </div>
        </>
      )}
    </div>
  );
}
