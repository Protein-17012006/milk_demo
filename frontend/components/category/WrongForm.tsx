"use client";

// The team's answer about one reading: the three buttons, and what was right when it is wrong. The check of readings
// and a product's card ask it the same way; only the check of readings hears the keys R, W and U.

import React, { useEffect, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { ApiProduct, ApiReviewQueueItem, ShelfVerdict } from "@/lib/api-types";
import { wrongOf, type Answer, type Wrong } from "@/lib/reading-answer";
import { useJustShown } from "@/lib/use-just-shown";
import { Answers, KEY, PRESSED, useAnswerKeys } from "@/components/common/AnswerBar";
import { Button } from "@/components/ui/Button";
import { focusTitle } from "@/components/ui/Dialog";
import { Select, TextField } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";

export type Asked = Pick<ApiReviewQueueItem, "sku_id" | "unit_count">;

function productOptions(products: ApiProduct[], not: string) {
  const others = products.filter((p) => p.sku_id !== not).sort((a, b) => a.sku_name.localeCompare(b.sku_name));
  return [{ value: "", label: "Choose a product" }, ...others.map((p) => ({ value: p.sku_id, label: p.sku_name }))];
}

interface WrongFormProps {
  reading: Asked;
  products: ApiProduct[];
  /** What was answered before, to start from. */
  chosen: Wrong | null;
  busy: boolean;
  onSave: (wrong: Wrong) => void;
  onCancel: () => void;
}

export function WrongForm({ reading, products, chosen, busy, onSave, onCancel }: WrongFormProps) {
  const [kind, setKind] = useState<Wrong["kind"] | null>(chosen?.kind ?? null);
  const [sku, setSku] = useState(chosen?.kind === "product" ? chosen.sku : "");
  const [units, setUnits] = useState(chosen?.kind === "number" ? String(chosen.units) : "");

  const { wrong, missing } = wrongOf(kind, sku, units, reading);
  const missingId = useId();
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => form.current?.querySelector<HTMLElement>("input:checked, input")?.focus(), []);

  const choice = (value: Wrong["kind"], label: string) => (
    <label className="flex min-h-10 cursor-pointer items-center gap-2.5 text-body">
      <input type="radio" name="wrong" checked={kind === value} onChange={() => setKind(value)} className="h-4 w-4 accent-[var(--cta-bg)]" />
      {label}
    </label>
  );

  return (
    <form
      ref={form}
      data-wrong-form
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.preventDefault(); // the window stays open
        if (!busy) onCancel();
      }}
      onSubmit={(e) => {
        e.preventDefault();
        if (wrong) onSave(wrong);
      }}
    >
      <fieldset disabled={busy}>
        <legend className="text-body font-medium">What is wrong?</legend>
        <div className="gap-x-6 sm:flex sm:flex-wrap">
          {choice("product", "It is another product")}
          {choice("number", "The number is wrong")}
          {choice("none", "It is not on the shelf")}
        </div>
        {kind === "product" && (
          <Select label="Product" options={productOptions(products, reading.sku_id)} value={sku} onChange={setSku} className="mb-2" />
        )}
        {kind === "number" && (
          <TextField
            label="Number of units"
            type="number"
            inputMode="numeric"
            min={1}
            max={99}
            value={units}
            onChange={(e) => setUnits(e.target.value)}
            className="mb-2 w-40"
          />
        )}
      </fieldset>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button kind="main" type="submit" disabled={!wrong} busy={busy} aria-describedby={missingId}>
          Save
        </Button>
        <Button kind="quiet" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <p id={missingId} role="status" data-missing className="ml-1 text-body text-[var(--text-secondary)]">
          {missing}
        </p>
      </div>
    </form>
  );
}

interface ReadingQuestionProps {
  reading: Asked;
  products: ApiProduct[];
  chosen?: Answer;
  /** A reading that is not waiting for an answer: it can only be said to be wrong. */
  wrongOnly?: boolean;
  /** The window hears R, W and U, and its photo is on show. */
  keys?: boolean;
  /** Over the question: what was read. */
  read?: string;
  /** Saves; resolves to false when it could not. */
  onSend: (answer: Answer) => Promise<boolean>;
  /** While the form of a wrong reading is open; keep it the same function between renders. */
  onEditing?: (editing: boolean) => void;
}

export function ReadingQuestion({ reading, products, chosen, wrongOnly = false, keys, read, onSend, onEditing }: ReadingQuestionProps) {
  const unknown = reading.sku_id === "UNRECOGNIZED";
  const [wrongOpen, setWrongOpen] = useState(false);
  const [tried, setTried] = useState<Answer | undefined>(chosen);
  const [sku, setSku] = useState(
    chosen?.action === "correct" && chosen.wrong.kind === "product" ? chosen.wrong.sku : ""
  );
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const place = useRef<HTMLDivElement>(null);
  const justShown = useJustShown(); // a double click on Right must not answer the next reading too

  // told from here, so that a form taken off the page is closed too
  useEffect(() => {
    if (!wrongOpen) return;
    onEditing?.(true);
    return () => onEditing?.(false);
  }, [wrongOpen, onEditing]);

  /** Esc or Cancel: the keyboard goes back to the button that opened the form. */
  const leaveForm = () => {
    flushSync(() => setWrongOpen(false));
    place.current?.querySelector<HTMLElement>("[data-key=W], button")?.focus();
  };

  const send = async (answer: Answer) => {
    if (justShown()) return;
    const dialog = place.current?.closest("dialog");
    setTried(answer);
    setBusy(true);
    setFailed(false);
    const saved = await onSend(answer);
    setBusy(false);
    setFailed(!saved);
    if (saved) setWrongOpen(false);
    focusTitle(dialog);
  };

  const answer = (verdict: ShelfVerdict) => {
    if (verdict === "wrong") setWrongOpen(true);
    else void send({ action: verdict === "right" ? "confirm" : "unsure" });
  };
  useAnswerKeys((asked) => {
    if (!keys || busy || wrongOpen || wrongOnly || asked === "compare") return;
    if (!unknown || asked === "unsure") answer(asked);
  });

  const plain = (action: "unsure" | "not_ours", label: string, key?: string) => (
    <Button
      className={`${PRESSED} ${key ? KEY : ""}`}
      aria-label={label}
      aria-keyshortcuts={key}
      data-key={key}
      aria-pressed={tried?.action === action}
      disabled={busy}
      onClick={() => void send({ action })}
    >
      {label}
    </Button>
  );

  let body: React.ReactNode;
  if (unknown) {
    body = (
      <>
        <p className="mb-2 text-body font-medium">What is it?</p>
        <div className="flex flex-wrap items-center gap-2">
          <Select label="Product" options={productOptions(products, reading.sku_id)} value={sku} onChange={setSku} disabled={busy} className="w-full sm:w-auto sm:flex-1" />
          <Button kind="main" disabled={!sku} busy={busy} onClick={() => void send({ action: "correct", wrong: { kind: "product", sku } })}>
            Save
          </Button>
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {plain("not_ours", "Not one of ours")}
          {plain("unsure", "Unsure", keys ? "U" : undefined)}
        </div>
      </>
    );
  } else if (wrongOpen) {
    body = (
      <WrongForm
        reading={reading}
        products={products}
        chosen={tried?.action === "correct" ? tried.wrong : null}
        busy={busy}
        onSave={(wrong) => void send({ action: "correct", wrong })}
        onCancel={leaveForm}
      />
    );
  } else if (wrongOnly) {
    body = <Button onClick={() => setWrongOpen(true)}>This reading is wrong</Button>;
  } else {
    body = (
      <Answers
        question="Is this reading right?"
        pressed={tried && { confirm: "right" as const, correct: "wrong" as const, unsure: "unsure" as const, not_ours: null }[tried.action]}
        disabled={busy}
        keys={keys}
        onAnswer={answer}
      />
    );
  }

  return (
    <div ref={place}>
      {read && <p className="mb-2 text-body text-[var(--text-secondary)]">{read}</p>}
      {body}
      {failed && (
        <Notice tone="problem" className="mt-2">
          Not saved. Try again.
        </Notice>
      )}
    </div>
  );
}
