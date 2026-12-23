"use client";

// The one box for every 6-digit code: from the authenticator app or from an email.

import React, { useEffect, useRef } from "react";
import { TextField } from "@/components/ui/Field";

type CodeFieldProps = {
  value: string;
  onChange: (value: string) => void;
  /** The label is only read aloud when the sentence above already says what the box is. */
  showLabel?: boolean;
};

export function CodeField({ value, onChange, showLabel = false }: CodeFieldProps) {
  const box = useRef<HTMLInputElement>(null);
  // Ready to type at once, and again after a wrong code was emptied.
  useEffect(() => {
    if (!value) box.current?.focus();
  }, [value]);

  return (
    <TextField
      ref={box}
      label="Code"
      hideLabel={!showLabel}
      value={value}
      // No maxLength: a code pasted with a space in it would lose its last digit.
      onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))}
      inputMode="numeric"
      autoComplete="one-time-code"
      placeholder="000000"
      className="[&_input]:text-center [&_input]:font-mono [&_input]:tracking-[0.3em]"
    />
  );
}

export const isCode = (code: string): boolean => /^\d{6}$/.test(code);
export const NOT_A_CODE = "Enter the 6 digits.";
