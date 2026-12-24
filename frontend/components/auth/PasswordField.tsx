"use client";

// A password box that can show what was typed, and for a new password the four rules under it.

import React, { useState } from "react";
import { passwordRules } from "@/lib/auth-ui";
import { TextField } from "@/components/ui/Field";

type PasswordFieldProps = Omit<React.ComponentPropsWithRef<"input">, "value" | "onChange" | "type"> & {
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** A new password: show what it still lacks. Cognito decides, so a missing rule blocks nothing. */
  rules?: boolean;
  /** Whose password it is, where the form has no email box: a password manager needs it to save the right one. */
  account?: string;
};

export function PasswordField({ label, value, onChange, rules = false, account, ...input }: PasswordFieldProps) {
  const [shown, setShown] = useState(false);
  return (
    <div>
      {account && <input type="email" name="username" autoComplete="username" value={account} readOnly hidden />}
      <TextField
        label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        type={shown ? "text" : "password"}
        autoComplete={rules ? "new-password" : "current-password"}
        end={
          <button type="button" className="show" aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown((s) => !s)}>
            {shown ? "Hide" : "Show"}
          </button>
        }
        className="field"
        {...input}
      />
      {rules && <Rules password={value} />}
    </div>
  );
}

/** The four rules of a new password, and which of them it keeps already. */
export function Rules({ password }: { password: string }) {
  return (
    <ul className="rules">
      {passwordRules(password).map((rule) => (
        <li key={rule.text} data-ok={rule.ok || undefined}>
          {/* The level of the site: an empty can, a full one. */}
          <i className="level" aria-hidden="true" />
          {rule.text}
          <span className="sr-only">{rule.ok ? ", done" : ", missing"}</span>
        </li>
      ))}
    </ul>
  );
}
