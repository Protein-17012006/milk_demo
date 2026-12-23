"use client";

// Logging in, one step at a time: email and password, then whatever Cognito asks for. Once a session exists the
// frame around the page (SignedOutOnly) goes to the Dashboard, so no step here does.

import React, { useState } from "react";
import Link from "next/link";
import { authProblem, endsSignIn, wrongCode, type AuthStep } from "@/lib/auth-ui";
import { PASSWORD_SAVED, useAuth, type SignInResult } from "@/lib/auth";
import { Button, FOCUS } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { AuthCard, FOOT_LINK, TAP } from "./AuthShell";
import { CodeField, isCode, NOT_A_CODE } from "./CodeField";
import { EmailCodeStep } from "./EmailCodeStep";
import { PasswordField } from "./PasswordField";
import { ResetStep } from "./ResetStep";
import { SetupStep } from "./SetupStep";
import { useAct } from "./use-act";

type Step = "login" | "code" | "setup" | "new-password" | "forgot" | "reset" | "email-code";
type Setup = Extract<SignInResult, { status: "MFA_SETUP_REQUIRED" }>;

export function LoginView() {
  const { signIn, completeNewPassword, submitTotpCode, verifyTotpSetup, forgotPassword, resendConfirmationCode, abandonSignIn } = useAuth();
  const { busy, problem, setProblem, clear, run } = useAct();
  const [step, setStep] = useState<Step>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<Setup | null>(null);
  /** The sentence under the title of the first two steps, when it is not the usual one. */
  const [news, setNews] = useState<string | null>(null);
  const [codeSent, setCodeSent] = useState(false);
  const [sendProblem, setSendProblem] = useState<string | null>(null);
  const [moved, setMoved] = useState(false); // not the first step the page showed

  const goTo = (next: Step, say: string | null = null) => {
    clear();
    setMoved(true);
    setStep(next);
    setCode("");
    setNewPassword("");
    setNews(say);
  };
  const backToLogin = () => {
    abandonSignIn(); // an answer still on its way must not log anybody in
    setPassword("");
    goTo("login");
  };

  const arrived = (result: SignInResult) => {
    if (result.status === "NEW_PASSWORD_REQUIRED") goTo("new-password");
    else if (result.status === "TOTP_REQUIRED") goTo("code");
    else if (result.status === "MFA_SETUP_REQUIRED") {
      setSetup(result);
      goTo("setup");
    }
  };

  /** A sign-up that was never finished is no mistake of this log-in: send a new code and finish it here. */
  const finishSignUp = () => {
    const open = (sent: boolean, why: string | null) => {
      goTo("email-code");
      setCodeSent(sent);
      setSendProblem(why);
    };
    run("email-code", () => resendConfirmationCode(email), () => open(true, null), (name, err) => {
      if (name === "NetworkError") return false;
      open(false, authProblem(err, "email-code"));
      return true;
    });
  };

  const tryPassword = () =>
    run("login", () => signIn(email, password), arrived, (name) => {
      if (name === "UserNotConfirmedException") finishSignUp();
      else if (name === "PasswordResetRequiredException") goTo("forgot", "Your password has to be reset. We email you a code to set a new one.");
      else {
        // the button that had the cursor was off while it waited
        document.getElementById("login-password")?.focus();
        return false;
      }
      return true;
    });

  /** The code and the temporary-password steps: when Cognito has forgotten the sign-in, only the first step helps. */
  const answer = (at: AuthStep, ask: () => Promise<SignInResult>, got = arrived) =>
    run(at, ask, got, (name, err) => {
      if (wrongCode(name)) setCode("");
      if (name === PASSWORD_SAVED) {
        setPassword(newPassword);
        goTo("login", "Your new password is saved. Log in again.");
        return true;
      }
      if (!endsSignIn(name, at)) return false;
      goTo("login");
      setProblem(authProblem(err, at));
      return true;
    });

  const submit = (check: () => string | null, act: () => void) => (e: React.FormEvent) => {
    e.preventDefault();
    const wrong = check();
    if (wrong) setProblem(wrong);
    else act();
  };
  const sixDigits = () => (isCode(code) ? null : NOT_A_CODE);
  const notice = problem && <Notice tone="problem">{problem}</Notice>;
  const main = (idle: string, waiting: string) => (
    <Button kind="main" type="submit" block busy={busy}>
      {busy ? waiting : idle}
    </Button>
  );
  const back = (
    <button type="button" onClick={backToLogin} className={`${FOOT_LINK} ${TAP} cursor-pointer max-md:-my-0.5`}>
      Back to log in
    </button>
  );

  if (step === "email-code") {
    return (
      <EmailCodeStep
        email={email}
        sent={codeSent}
        firstProblem={sendProblem}
        // Confirmed: log in with the password already typed.
        onConfirmed={() => {
          goTo("login");
          tryPassword();
        }}
        foot={back}
      />
    );
  }
  if (step === "reset") {
    return (
      <ResetStep
        email={email}
        onDone={() => {
          setPassword("");
          goTo("login", "Password updated. Log in with your new password.");
        }}
        foot={back}
      />
    );
  }
  if (step === "code") {
    return (
      <AuthCard key={step} title="Enter your code" lead="6-digit code from your authenticator app" foot={back}>
        <form onSubmit={submit(sixDigits, () => answer("code", () => submitTotpCode(code)))} noValidate className="space-y-4">
          <CodeField value={code} onChange={setCode} />
          {notice}
          {main("Log in", "Logging in...")}
        </form>
      </AuthCard>
    );
  }
  if (step === "setup" && setup) {
    return (
      <AuthCard key={step} title="Set up your authenticator app" foot={back}>
        <form onSubmit={submit(sixDigits, () => answer("setup", () => verifyTotpSetup(code)))} noValidate className="space-y-4">
          <SetupStep secretCode={setup.secretCode} otpauthUri={setup.otpauthUri} />
          <CodeField value={code} onChange={setCode} showLabel />
          {notice}
          {main("Finish", "Finishing...")}
        </form>
      </AuthCard>
    );
  }
  if (step === "new-password") {
    const empty = () => (newPassword ? null : "Enter a new password.");
    // The temporary password is over: should the next step take too long, the form must hold the one that works.
    const keepNewPassword = () =>
      answer("setup", () => completeNewPassword(newPassword), (next) => {
        setPassword(newPassword);
        arrived(next);
      });
    return (
      <AuthCard key={step} title="Choose a new password" lead="Your password was temporary. Choose your own." foot={back} arrived={moved}>
        <form onSubmit={submit(empty, keepNewPassword)} noValidate className="space-y-4">
          <PasswordField label="New password" value={newPassword} onChange={setNewPassword} rules account={email} />
          {notice}
          {main("Save new password", "Saving...")}
        </form>
      </AuthCard>
    );
  }
  if (step === "forgot") {
    const empty = () => (email.trim() ? null : "Enter your email.");
    const send = () => run("forgot", () => forgotPassword(email), () => goTo("reset"));
    return (
      <AuthCard key={step} title="Reset your password" lead={news ?? "We email you a code to set a new password."} foot={back} arrived={moved}>
        <form onSubmit={submit(empty, send)} noValidate className="space-y-4">
          <TextField label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          {notice}
          {main("Send code", "Sending...")}
        </form>
      </AuthCard>
    );
  }

  const both = () => (email.trim() && password ? null : "Enter your email and password.");
  return (
    <AuthCard
      key={step}
      title="Log in"
      arrived={moved}
      lead={news ?? undefined}
      foot={
        <>
          No account yet?
          <Link href="/register/" className={`${FOOT_LINK} ${TAP} max-md:-my-2.5`}>
            Sign up
          </Link>
        </>
      }
    >
      <form onSubmit={submit(both, tryPassword)} noValidate className="space-y-4">
        <TextField id="login-email" name="email" label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <PasswordField id="login-password" name="password" label="Password" value={password} onChange={setPassword} />
        <div className="-mt-2 flex justify-end">
          <button
            type="button"
            onClick={() => goTo("forgot")}
            className={`cursor-pointer rounded text-note text-[var(--text-secondary)] underline-offset-4 hover:underline ${TAP} max-md:-my-1 ${FOCUS}`}
          >
            Forgot your password?
          </button>
        </div>
        {notice}
        {main("Log in", "Logging in...")}
      </form>
    </AuthCard>
  );
}
