"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Check, Circle, Eye, EyeOff, Loader2 } from "lucide-react";
import { useAuth } from "@/lib/auth";

export function RegisterView() {
  const router = useRouter();
  const { signUp, confirmSignUp, resendConfirmationCode } = useAuth();

  const [step, setStep] = useState<"FORM" | "CONFIRM" | "DONE">("FORM");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const passwordChecks = useMemo(
    () => [
      { label: "At least 8 characters", met: password.length >= 8 },
      { label: "Contains 1 number", met: /\d/.test(password) },
      {
        label: "Contains uppercase & lowercase letters",
        met: /[a-z]/.test(password) && /[A-Z]/.test(password),
      },
      {
        label: "Contains 1 special character",
        met: /[^A-Za-z0-9]/.test(password),
      },
    ],
    [password]
  );

  const allRulesMet = passwordChecks.every((r) => r.met);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);

    if (!email.trim()) {
      setErrorMsg("Please enter a valid email address.");
      return;
    }
    if (!allRulesMet) {
      setErrorMsg("Password must satisfy all security criteria above.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const { userConfirmed } = await signUp(email, password);
      if (userConfirmed) {
        setStep("DONE");
      } else {
        setStep("CONFIRM");
        setInfoMsg(
          `A 6-digit verification code has been sent to ${email.trim().toLowerCase()}.`
        );
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not create account."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmCode = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrorMsg(null);
    if (!verificationCode.trim()) {
      setErrorMsg("Please enter the verification code from your email.");
      return;
    }
    setSubmitting(true);
    try {
      await confirmSignUp(email, verificationCode);
      setStep("DONE");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Verification code is invalid."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleResend = async () => {
    setErrorMsg(null);
    try {
      await resendConfirmationCode(email);
      setInfoMsg("A fresh verification code was sent to your email.");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not resend code."
      );
    }
  };

  return (
    <div className="w-full rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-7">
      <h1 className="text-[24px] font-medium leading-tight tracking-[-0.02em] text-[var(--text-primary)]">
        {step === "CONFIRM"
          ? "Verify your email"
          : step === "DONE"
            ? "Account created"
            : "Create your Project A account"}
      </h1>
      <p className="mt-1.5 text-[13.5px] font-normal text-[var(--text-secondary)]">
        {step === "DONE"
          ? "Your email is verified. An administrator has to approve the account before it can see shelf data."
          : "Get started with shelf monitoring and store analytics in minutes."}
      </p>

      {step === "FORM" && (
        <>
          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label
                htmlFor="register-email"
                className="block text-[13px] font-medium text-[var(--text-secondary)]"
              >
                Email
              </label>
              <input
                id="register-email"
                name="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@company.com"
                className="mt-1.5 h-10 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] transition-colors focus:border-[var(--text-muted)] focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="register-password"
                className="block text-[13px] font-medium text-[var(--text-secondary)]"
              >
                Password
              </label>
              <div className="relative mt-1.5">
                <input
                  id="register-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Create a strong password"
                  className="h-10 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] pl-3 pr-10 text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] transition-colors focus:border-[var(--text-muted)] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 flex h-7 w-7 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer"
                >
                  {showPassword ? (
                    <EyeOff className="h-[17px] w-[17px]" strokeWidth={1.8} />
                  ) : (
                    <Eye className="h-[17px] w-[17px]" strokeWidth={1.8} />
                  )}
                </button>
              </div>

              <ul className="mt-2.5 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                {passwordChecks.map((rule) => (
                  <li
                    key={rule.label}
                    className={`flex items-center gap-1.5 text-[12px] transition-colors ${
                      rule.met ? "text-[var(--success-text)]" : "text-[var(--text-muted)]"
                    }`}
                  >
                    {rule.met ? (
                      <Check className="h-3.5 w-3.5 shrink-0" strokeWidth={2.4} />
                    ) : (
                      <Circle
                        className="h-3 w-3 shrink-0 text-[var(--text-muted)]"
                        strokeWidth={2}
                      />
                    )}
                    <span>{rule.label}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <label
                htmlFor="register-confirm"
                className="block text-[13px] font-medium text-[var(--text-secondary)]"
              >
                Confirm Password
              </label>
              <div className="relative mt-1.5">
                <input
                  id="register-confirm"
                  name="confirmPassword"
                  type={showConfirm ? "text" : "password"}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter your password"
                  className="h-10 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] pl-3 pr-10 text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] transition-colors focus:border-[var(--text-muted)] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowConfirm((prev) => !prev)}
                  aria-label={
                    showConfirm
                      ? "Hide confirm password"
                      : "Show confirm password"
                  }
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 flex h-7 w-7 items-center justify-center rounded-lg text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer"
                >
                  {showConfirm ? (
                    <EyeOff className="h-[17px] w-[17px]" strokeWidth={1.8} />
                  ) : (
                    <Eye className="h-[17px] w-[17px]" strokeWidth={1.8} />
                  )}
                </button>
              </div>
            </div>

            <p className="pt-0.5 text-[12px] leading-relaxed text-[var(--text-secondary)]">
              A new account needs an administrator&apos;s approval before it can see shelf data.
            </p>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13.5px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] disabled:opacity-50 cursor-pointer"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{submitting ? "Creating account..." : "Sign up"}</span>
            </button>
          </form>
        </>
      )}

      {step === "CONFIRM" && (
        <form onSubmit={handleConfirmCode} className="mt-5 space-y-4">
          <input
            type="text"
            inputMode="numeric"
            value={verificationCode}
            onChange={(e) => setVerificationCode(e.target.value)}
            placeholder="Enter 6-digit verification code"
            className="h-11 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-center font-mono text-[16px] tracking-[0.25em] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] transition-colors focus:border-[var(--text-muted)] focus:outline-none"
          />
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13.5px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] disabled:opacity-50 cursor-pointer"
          >
            {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
            <span>Verify email</span>
          </button>
          <button
            type="button"
            onClick={handleResend}
            className="w-full text-center text-[13px] font-medium text-[var(--text-secondary)] underline-offset-4 transition-colors hover:text-[var(--text-primary)] hover:underline cursor-pointer"
          >
            Resend verification code
          </button>
        </form>
      )}

      {step === "DONE" && (
        <div className="mt-5 space-y-4">
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--success-bg)] p-4 text-[13px] text-[var(--success-text)]">
            Email verified for <strong>{email}</strong>. You can sign in now; shelf data appears once an
            administrator approves the account.
          </div>
          <button
            type="button"
            onClick={() => router.push("/login")}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13.5px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] cursor-pointer"
          >
            Continue to Log in
          </button>
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="mt-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--danger-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--danger-text)]"
        >
          {errorMsg}
        </div>
      )}

      {infoMsg && (
        <div
          role="status"
          className="mt-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--cta-soft-text)]"
        >
          {infoMsg}
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-2 text-[13px] text-[var(--text-secondary)]">
        <p>
          Already have an account?{" "}
          <Link
            href="/login"
            className="font-medium text-[var(--text-primary)] underline-offset-4 hover:underline"
          >
            Log in
          </Link>
        </p>
        <Link
          href="/home"
          className="text-[12.5px] text-[var(--text-muted)] underline-offset-4 transition-colors hover:text-[var(--text-primary)] hover:underline"
        >
          Back to Workspace
        </Link>
      </div>
    </div>
  );
}
