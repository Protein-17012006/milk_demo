"use client";

// The second half of a forgotten password: the emailed code and the new password.

import React, { useState } from "react";
import { wrongCode } from "@/lib/auth-ui";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/Button";
import { AuthCard, Under } from "./AuthShell";
import { CodeField, isCode, NOT_A_CODE } from "./CodeField";
import { PasswordField } from "./PasswordField";
import { useAct, useCooldown } from "./use-act";

export function ResetStep({ email, onDone, foot }: { email: string; onDone: () => void; foot: React.ReactNode }) {
  const { forgotPassword, confirmForgotPassword } = useAuth();
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [news, setNews] = useState<string | null>(null);
  const save = useAct();
  const resend = useAct();
  const { cooling, start } = useCooldown(true);
  const address = email.trim().toLowerCase();

  const forget = () => {
    setNews(null);
    save.clear();
    resend.clear();
  };
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    forget();
    if (!isCode(code)) return save.setProblem(NOT_A_CODE);
    if (!password) return save.setProblem("Enter a new password.");
    save.run("reset", () => confirmForgotPassword(address, code, password), onDone, (name) => {
      if (wrongCode(name)) setCode("");
    });
  };
  // A code that is too old says "Send a new one", so this step can.
  const again = () => {
    forget();
    resend.run("forgot", () => forgotPassword(address), () => {
      start();
      setCode("");
      setNews("A new code is on its way.");
    });
  };
  const problem = save.problem ?? resend.problem;

  return (
    <AuthCard title="Choose a new password" lead={`We sent a code to ${address}.`}>
      <form onSubmit={submit} noValidate>
        <CodeField value={code} onChange={setCode} showLabel />
        <PasswordField label="New password" value={password} onChange={setPassword} rules account={address} />
        <Under problem={problem} news={news} />
        <div className="acts">
          <Button kind="main" type="submit" className="button" busy={save.busy}>
            {save.busy ? "Saving..." : "Save new password"}
          </Button>
          <button type="button" className="link" disabled={cooling || resend.busy} aria-busy={resend.busy || undefined} onClick={again}>
            {resend.busy ? "Sending..." : "Send a new code"}
          </button>
          {foot}
        </div>
      </form>
    </AuthCard>
  );
}
