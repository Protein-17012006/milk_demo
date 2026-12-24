"use client";

// How the team answers, the same over an alert and over a reading: a bar that stays in sight, the question with its three
// buttons and their keys R, W and U, the way back to the one before, and what became of the last answer.

import React, { useEffect, useRef } from "react";
import type { ShelfVerdict } from "@/lib/api-types";
import { ANSWERS, askedBy, COMPARE_KEY, letterOf } from "@/lib/photo-keys";
import { Button } from "@/components/ui/Button";

/** The key's letter on its button. It is drawn, not written: the button is still called "Right". A phone has no keys. */
export const KEY =
  "after:ml-0.5 after:flex after:h-5 after:min-w-5 after:items-center after:justify-center after:rounded-[4px] after:border after:border-[var(--field)] after:text-note after:leading-none after:text-[var(--text-secondary)] after:content-[attr(data-key)] [@media(hover:none)]:after:hidden";

export const PRESSED = "aria-pressed:border-[var(--text-primary)] aria-pressed:bg-[var(--surface-pill-hover)]";

/** Hears the keys of the window wherever the focus is, but not while somebody writes in a field. onRelease: the key that
 * compares was let go, or the window was left with it down. */
export function useAnswerKeys(onAsk: (asked: ShelfVerdict | "compare") => void, onRelease?: () => void) {
  const latest = useRef({ onAsk, onRelease });
  useEffect(() => {
    latest.current = { onAsk, onRelease };
  });
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      const at = e.target instanceof Element ? e.target : null;
      const asked = askedBy(e, e.isComposing || Boolean(at?.closest("input, textarea, select, [contenteditable]")));
      if (asked) latest.current.onAsk(asked);
    };
    const release = () => latest.current.onRelease?.();
    const up = (e: KeyboardEvent) => letterOf(e) === COMPARE_KEY && release();
    document.addEventListener("keydown", down);
    document.addEventListener("keyup", up);
    window.addEventListener("blur", release); // the key can be let go in another window
    return () => {
      document.removeEventListener("keydown", down);
      document.removeEventListener("keyup", up);
      window.removeEventListener("blur", release);
    };
  }, []);
}

interface AnswersProps {
  question: string;
  /** The answer given, or tried. */
  pressed: ShelfVerdict | null | undefined;
  /** The answer on its way. */
  busy?: ShelfVerdict | null;
  disabled?: boolean;
  /** The window hears the keys, so the buttons show them. */
  keys?: boolean;
  onAnswer: (answer: ShelfVerdict) => void;
}

export function Answers({ question, pressed, busy = null, disabled = false, keys = false, onAnswer }: AnswersProps) {
  return (
    <div role="group" aria-label={question} className="flex flex-wrap items-center gap-x-4 gap-y-2 max-sm:w-full">
      <p className="text-body font-semibold">{question}</p>
      <div className="grid grid-cols-3 gap-2 max-sm:w-full sm:w-[360px]">
        {ANSWERS.map((a) => (
          <Button
            key={a.id}
            block
            aria-label={a.label}
            aria-keyshortcuts={keys ? a.key : undefined}
            data-key={a.key}
            aria-pressed={pressed === a.id}
            busy={busy === a.id}
            disabled={disabled || busy !== null}
            onClick={() => onAnswer(a.id)}
            className={`${PRESSED} ${keys ? KEY : ""}`}
          >
            {a.label}
          </Button>
        ))}
      </div>
    </div>
  );
}

interface AnswerBarProps {
  /** Goes back to the one answered before; without it there is none. */
  onBack?: (() => void) | null;
  /** More buttons beside Back. */
  tools?: React.ReactNode;
  /** "Saved. 153 left." The window itself says it aloud. */
  said?: string;
  problem?: string | null;
  /** What the answers are for. */
  note?: React.ReactNode;
  children?: React.ReactNode;
}

/** For a <Dialog bar>: it sticks to the foot of the window. */
export function AnswerBar({ onBack, tools, said, problem, note, children }: AnswerBarProps) {
  return (
    <div data-answer-bar className="sticky bottom-0 z-20 -mx-4 mt-3 border-t-[1.5px] border-[var(--steel)] bg-[var(--surface-elevated)] px-4 py-3 sm:-mx-5 sm:px-5">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2.5">
        {(onBack || tools) && (
          <div className="flex gap-2 max-sm:order-last">
            {onBack && <Button onClick={onBack}>Back</Button>}
            {tools}
          </div>
        )}
        {children && <div className="min-w-0 has-[form]:order-first has-[form]:w-full max-sm:w-full sm:ml-auto">{children}</div>}
      </div>
      {problem && (
        <p role="alert" className="mt-2 text-body text-[var(--danger-text)] sm:text-right">
          {problem}
        </p>
      )}
      {(said || note) && (
        <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5">
          {said && (
            <p data-saved className="text-body font-semibold">
              {said}
            </p>
          )}
          {note && <p className="ml-auto text-note text-[var(--text-muted)] max-sm:ml-0">{note}</p>}
        </div>
      )}
    </div>
  );
}
