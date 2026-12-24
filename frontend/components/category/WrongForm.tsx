"use client";

// The team's way, on a product's card, to say that a reading is wrong: one button, and the form that asks what is right.

import React, { useEffect, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { ApiProduct } from "@/lib/api-types";
import { wrongOf, type Reading, type Wrong } from "@/lib/reading-answer";
import { Button } from "@/components/ui/Button";
import { focusTitle } from "@/components/ui/Dialog";
import { Select, TextField } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";

type Asked = Pick<Reading, "sku_id" | "unit_count">;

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

function WrongForm({ reading, products, chosen, busy, onSave, onCancel }: WrongFormProps) {
  const [kind, setKind] = useState<Wrong["kind"] | null>(chosen?.kind ?? null);
  const [sku, setSku] = useState(chosen?.kind === "product" ? chosen.sku : "");
  const [units, setUnits] = useState(chosen?.kind === "number" ? String(chosen.units) : "");

  const { wrong, missing } = wrongOf(kind, sku, units, reading);
  const missingId = useId();
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => form.current?.querySelector<HTMLElement>("input:checked, input")?.focus(), []);
  // the form opens, and grows with a choice, under the fold of a phone's window: all of it, to Save, comes into view
  useEffect(() => {
    // braces: a browser may answer a scroll with a value, which React would take for the way to clean up
    form.current?.scrollIntoView({ block: "nearest" });
  }, [kind]);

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
      <p className="mt-2 text-note text-[var(--text-muted)]">Your answer is saved with the photo. The number on the shelf stays.</p>
    </form>
  );
}

interface ReadingQuestionProps {
  reading: Asked;
  products: ApiProduct[];
  /** Saves; resolves to false when it could not. */
  onSend: (wrong: Wrong) => Promise<boolean>;
  /** While the form is open; keep it the same function between renders. */
  onEditing?: (editing: boolean) => void;
}

export function ReadingQuestion({ reading, products, onSend, onEditing }: ReadingQuestionProps) {
  const [wrongOpen, setWrongOpen] = useState(false);
  const [tried, setTried] = useState<Wrong | null>(null); // the form opens again with it
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const place = useRef<HTMLDivElement>(null);

  // told from here, so that a form taken off the page is closed too
  useEffect(() => {
    if (!wrongOpen) return;
    onEditing?.(true);
    return () => onEditing?.(false);
  }, [wrongOpen, onEditing]);

  /** Esc or Cancel: the keyboard goes back to the button that opened the form. */
  const leaveForm = () => {
    flushSync(() => setWrongOpen(false));
    place.current?.querySelector<HTMLElement>("button")?.focus();
  };

  const send = async (wrong: Wrong) => {
    const dialog = place.current?.closest("dialog");
    setTried(wrong);
    setBusy(true);
    setFailed(false);
    const saved = await onSend(wrong);
    setBusy(false);
    setFailed(!saved);
    if (saved) setWrongOpen(false);
    focusTitle(dialog);
  };

  return (
    <div ref={place}>
      {wrongOpen ? (
        <WrongForm reading={reading} products={products} chosen={tried} busy={busy} onSave={(wrong) => void send(wrong)} onCancel={leaveForm} />
      ) : (
        <Button onClick={() => setWrongOpen(true)}>This reading is wrong</Button>
      )}
      {failed && (
        <Notice tone="problem" className="mt-2">
          Not saved. Try again.
        </Notice>
      )}
    </div>
  );
}
