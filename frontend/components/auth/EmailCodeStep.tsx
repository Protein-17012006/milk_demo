"use client";

// The code Cognito emails to confirm an address: after signing up, or when a log-in finds a sign-up never finished.

import React, { useState } from "react";
import { wrongCode } from "@/lib/auth-ui";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { AuthCard } from "./AuthShell";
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
    <AuthCard title="Confirm your email" lead={fresh ? `We sent a 6-digit code to ${address}.` : `Enter the 6-digit code we emailed to ${address}.`} foot={foot}>
      <form onSubmit={submit} noValidate className="space-y-4">
        <CodeField value={code} onChange={setCode} />
        {problem && <Notice tone="problem">{problem}</Notice>}
        {news && <Notice>{news}</Notice>}
        <Button kind="main" type="submit" block busy={confirm.busy}>
          {confirm.busy ? "Confirming..." : "Confirm"}
        </Button>
        <Button kind="quiet" block busy={resend.busy} disabled={cooling} onClick={again}>
          {resend.busy ? "Sending..." : "Send a new code"}
        </Button>
      </form>
    </AuthCard>
  );
}
