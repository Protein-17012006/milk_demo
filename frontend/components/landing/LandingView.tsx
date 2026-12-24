"use client";

// The landing page: what the site shows, how it gets there, and what happens to people in the picture.

import React from "react";
import { useAuth } from "@/lib/auth";
import { LANDING } from "@/lib/landing-ui";
import { AFTER_SIGN_IN } from "@/lib/shell-ui";
import { AuthShell } from "@/components/auth/AuthShell";
import { LinkButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";

const HEADING = "text-title font-medium tracking-[-0.01em]";

export function LandingView() {
  const { isLoading, isAuthenticated } = useAuth();
  return (
    <AuthShell wide>
      <div className="space-y-8">
        <div className="text-center">
          <h1 className="text-balance text-page font-medium tracking-[-0.02em] sm:text-number">{LANDING.title}</h1>
          <p className="mx-auto mt-3 max-w-[520px] text-title text-[var(--text-secondary)]">{LANDING.lead}</p>
          {/* Until the stored session is read, neither way in is offered: the button would change under the finger. */}
          <div className="mt-5 flex h-10 items-center justify-center">
            {isLoading ? (
              <Skeleton className="h-9 w-[120px] rounded-full" />
            ) : (
              <LinkButton kind="main" href={isAuthenticated ? `${AFTER_SIGN_IN}/` : "/login/"}>
                {isAuthenticated ? "Open the Dashboard" : "Log in"}
              </LinkButton>
            )}
          </div>
        </div>

        <Card title="What you see">
          <ul className="space-y-2.5">
            {LANDING.states.map((s) => (
              <li key={s.status} className="flex items-center gap-3">
                <StockState status={s.status} />
                <span className="min-w-0 text-body text-[var(--text-secondary)]">{s.text}</span>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-body text-[var(--text-muted)]">{LANDING.after}</p>
        </Card>

        <section>
          <h2 className={HEADING}>How it works</h2>
          <ol className="mt-3 grid gap-4 sm:grid-cols-3">
            {LANDING.steps.map((step) => (
              <li key={step.title} className="border-t border-[var(--border-strong)] pt-3">
                <p className="text-body font-medium">{step.title}</p>
                <p className="mt-1 text-body text-[var(--text-muted)]">{step.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section>
          <h2 className={HEADING}>{LANDING.privacyTitle}</h2>
          <p className="mt-2 text-body text-[var(--text-secondary)]">{LANDING.privacy}</p>
        </section>
      </div>
    </AuthShell>
  );
}
