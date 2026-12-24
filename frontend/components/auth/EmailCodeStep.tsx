"use client";

// The code Cognito emails to confirm an address: after signing up, or when a log-in finds a sign-up never finished.

import React, { useState } from "react";
import { wrongCode } from "@/lib/auth-ui";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/Button";
import { AuthCard, Under } from "./AuthShell";
import { CodeField, isCode, NOT_A_CODE } from "./CodeField";
import { useAct, useCooldown } from "./use-act";

interface EmailCodeStepProps {
  email: string;
  /** A code was sent just now. */
  sent: boolean;
  /** Why no new code could be sent on the way here. */
  firstProblem?: string | null;
  onConfirmed: () => void;
  foot: React.ReactNode;
}

export function EmailCodeStep({ email, sent, firstProblem = null, onConfirmed, foot }: EmailCodeStepProps) {
  const { confirmSignUp, resendConfirmationCode } = useAuth();
  const [code, setCode] = useState("");
  const [fresh, setFresh] = useState(sent);
  const [news, setNews] = useState<string | null>(null);
  const [before, setBefore] = useState(firstProblem);
  const confirm = useAct();
  const resend = useAct();
  const { cooling, start } = useCooldown(sent);
  const address = email.trim().toLowerCase();

  const forget = () => {
    setBefore(null);
    setNews(null);
    confirm.clear();
    resend.clear();
  };
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    forget();
    if (!isCode(code)) return confirm.setProblem(NOT_A_CODE);
    confirm.run("email-code", () => confirmSignUp(address, code), onConfirmed, (name) => {
      if (wrongCode(name)) setCode("");
    });
  };
  const again = () => {
    forget();
    resend.run("email-code", () => resendConfirmationCode(address), () => {
      start();
      setFresh(true);
      setCode("");
      setNews("A new code is on its way.");
    });
  };
  const problem = confirm.problem ?? resend.problem ?? before;

  return (
    <AuthCard title="Confirm your email" lead={fresh ? `We sent a 6-digit code to ${address}.` : `Enter the 6-digit code we emailed to ${address}.`}>
      <form onSubmit={submit} noValidate>
        <CodeField value={code} onChange={setCode} />
        <Under problem={problem} news={news} />
        <div className="acts">
          <Button kind="main" type="submit" className="button" busy={confirm.busy}>
            {confirm.busy ? "Confirming..." : "Confirm"}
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
