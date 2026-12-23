"use client";

// A password box with an eye to read what was typed, and for a new password the four rules under it.

import React, { useState } from "react";
import { Check, Circle, Eye, EyeOff } from "lucide-react";
import { passwordRules } from "@/lib/auth-ui";
import { IconButton } from "@/components/ui/Button";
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
        end={<IconButton label={shown ? "Hide password" : "Show password"} icon={shown ? EyeOff : Eye} onClick={() => setShown((s) => !s)} className="-mr-2" />}
        {...input}
      />
      {rules && (
        <ul className="mt-2 grid gap-1 text-note sm:grid-cols-2">
          {passwordRules(value).map((rule) => {
            const Mark = rule.ok ? Check : Circle;
            return (
              <li key={rule.text} className={`flex items-center gap-1.5 ${rule.ok ? "text-[var(--success-text)]" : "text-[var(--text-muted)]"}`}>
                <Mark aria-hidden="true" className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
                {rule.text}
                <span className="sr-only">{rule.ok ? ", done" : ", missing"}</span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
