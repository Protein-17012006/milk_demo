"use client";

// Signing up: email and one password, the emailed code, then what happens next.

import React, { useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { Button, LinkButton } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { AuthCard, FOOT_LINK, TAP } from "./AuthShell";
import { EmailCodeStep } from "./EmailCodeStep";
import { PasswordField } from "./PasswordField";
import { useAct } from "./use-act";

export function RegisterView() {
  const { signUp } = useAuth();
  const { busy, problem, setProblem, run } = useAct();
  const [step, setStep] = useState<"form" | "code" | "done">("form");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) return setProblem("Enter your email and a password.");
    run("sign-up", () => signUp(email, password), ({ userConfirmed }) => setStep(userConfirmed ? "done" : "code"));
  };

  if (step === "code") {
    return (
      <EmailCodeStep
        email={email}
        sent
        onConfirmed={() => setStep("done")}
        // "Log in" too: a confirmation whose answer was lost leaves the address confirmed, with nothing left to do here.
        foot={
          <div className="flex gap-6">
            <button type="button" onClick={() => setStep("form")} className={`${FOOT_LINK} ${TAP} cursor-pointer max-md:-my-0.5`}>
              Change the email
            </button>
            <Link href="/login/" className={`${FOOT_LINK} ${TAP} max-md:-my-0.5`}>
              Log in
            </Link>
          </div>
        }
      />
    );
  }

  if (step === "done") {
    return (
      <AuthCard key={step} title="Account created" lead="An administrator now has to approve it. Your first log-in asks for an authenticator app on your phone.">
        <LinkButton kind="main" href="/login/" block>
          Log in
        </LinkButton>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      key={step}
      title="Create an account"
      lead="An administrator approves each new account."
      foot={
        <>
          Already have an account?
          <Link href="/login/" className={`${FOOT_LINK} ${TAP} max-md:-my-2.5`}>
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={submit} noValidate className="space-y-4">
        <TextField id="register-email" name="email" label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <PasswordField id="register-password" name="password" label="Password" value={password} onChange={setPassword} rules />
        {problem && <Notice tone="problem">{problem}</Notice>}
        <Button kind="main" type="submit" block busy={busy}>
          {busy ? "Signing up..." : "Sign up"}
        </Button>
      </form>
    </AuthCard>
  );
}
