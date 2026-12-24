"use client";

// Signing up: email and one password, the emailed code, then what happens next.

import React, { useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { Button, LinkButton } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { AuthCard, Under } from "./AuthShell";
import { EmailCodeStep } from "./EmailCodeStep";
import { PasswordField } from "./PasswordField";
import { useAct } from "./use-act";

export function RegisterView() {
  const { signUp, resendConfirmationCode } = useAuth();
  const { busy, problem, setProblem, run } = useAct();
  const [step, setStep] = useState<"form" | "code" | "done">("form");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [moved, setMoved] = useState(false); // not the first step the page showed
  const [taken, setTaken] = useState(false); // the address has an account, perhaps one whose code was never typed
  const [earlier, setEarlier] = useState(false); // confirming that account: its password is the one of the first sign-up

  const goTo = (next: "form" | "code" | "done") => {
    setMoved(true);
    setTaken(false);
    setStep(next);
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setTaken(false);
    setEarlier(false);
    if (!email.trim() || !password) return setProblem("Enter your email and a password.");
    run("sign-up", () => signUp(email, password), ({ userConfirmed }) => goTo(userConfirmed ? "done" : "code"), (name) => {
      setTaken(name === "UsernameExistsException");
      return false;
    });
  };

  if (step === "code") {
    return (
      <EmailCodeStep
        email={email}
        sent
        onConfirmed={() => goTo("done")}
        // "Log in" too: a confirmation whose answer was lost leaves the address confirmed, with nothing left to do here.
        foot={
          <>
            <button type="button" onClick={() => goTo("form")} className="link">
              Change the email
            </button>
            <Link href="/login/" className="link">
              Log in
            </Link>
          </>
        }
      />
    );
  }

  if (step === "done") {
    return (
      <AuthCard key={step} arrived={moved} title="Account created" lead={`${earlier ? "Its password is the one you chose the first time. " : ""}An administrator now has to approve it. Your first log-in asks for an authenticator app on your phone.`}>
        <div className="acts alone">
          <LinkButton kind="main" href="/login/" className="button">
            Log in
          </LinkButton>
        </div>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      key={step}
      arrived={moved}
      title="Create an account"
      large
      lead="An administrator approves each new account."
    >
      <form onSubmit={submit} noValidate>
        <TextField id="register-email" name="email" className="field" label="Email" type="email" autoComplete="email" value={email} onChange={(e) => { setEmail(e.target.value); setTaken(false); }} />
        <PasswordField id="register-password" name="password" label="Password" value={password} onChange={setPassword} rules />
        <Under problem={problem} />
        {/* Asked for, not sent by itself: Cognito accepts a resend for a confirmed account too, so it cannot tell the two apart. */}
        {taken && (
          <button type="button" disabled={busy} onClick={() => run("email-code", () => resendConfirmationCode(email), () => { setEarlier(true); goTo("code"); })} className="link lost-code">
            Never entered the code from the email? Get a new one
          </button>
        )}
        <div className="acts">
          <Button kind="main" type="submit" className="button" busy={busy}>
            {busy ? "Signing up..." : "Sign up"}
          </Button>
          <p>
            Already have an account?{" "}
            <Link href="/login/" className="link">
              Log in
            </Link>
          </p>
        </div>
      </form>
    </AuthCard>
  );
}
