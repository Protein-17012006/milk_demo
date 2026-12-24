"use client";

// The bar and the column the public pages share, and the card every step of log in and sign up is drawn in.

import React, { useEffect, useId, useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Moon, Sun } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { AFTER_SIGN_IN } from "@/lib/shell-ui";
import { useTheme } from "@/lib/theme-provider";
import { FOCUS, IconButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";

interface AuthShellProps {
  children: React.ReactNode;
  /** The landing page's column, wider than a form's. */
  wide?: boolean;
}

/** The frame of the public pages (landing, login, register): the brand bar and one centred column. */
export function AuthShell({ children, wide = false }: AuthShellProps) {
  const { isDark, toggle } = useTheme();
  const themeLabel = isDark ? "Switch to light mode" : "Switch to dark mode";

  return (
    <div className="flex min-h-screen w-full flex-col bg-[var(--shell-bg)] text-[var(--text-primary)]">
      <header className="flex h-[60px] w-full shrink-0 items-center justify-between px-5 sm:px-8">
        <Link
          href="/"
          className="flex min-h-10 items-center gap-2.5 text-[var(--text-primary)] hover:opacity-90 transition-opacity"
        >
          <Image
            src="/images/logo-database.png"
            alt="Project A logo"
            width={26}
            height={26}
            className="h-[26px] w-[26px] object-contain"
            priority
          />
          <span className="text-title font-medium tracking-[-0.02em]">
            Project A
          </span>
        </Link>
        <IconButton label={themeLabel} icon={isDark ? Sun : Moon} onClick={toggle} data-theme-toggle />
      </header>

      <main className="flex flex-1 flex-col items-center justify-center px-5 py-8">
        <div className={`w-full ${wide ? "max-w-[720px]" : "max-w-[420px]"}`}>{children}</div>
      </main>
    </div>
  );
}

/** The link at the foot of a step, to the other page. */
export const FOOT_LINK = `rounded font-medium text-[var(--text-primary)] underline-offset-4 hover:underline ${FOCUS}`;

/** A text link or button, 40 px to a finger on a phone. Each user takes the height back with a negative margin. */
export const TAP = "max-md:inline-flex max-md:min-h-10 max-md:items-center";

interface AuthCardProps {
  title: string;
  /** One sentence under the title: what to do, or what was just sent. */
  lead?: string;
  foot?: React.ReactNode;
  /** The card took the place of another step: unless a box in it took the cursor, the title does. */
  arrived?: boolean;
  children: React.ReactNode;
}

export function AuthCard({ title, lead, foot, arrived = false, children }: AuthCardProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const leadId = useId();
  // The button that was pressed is gone with its step; without this a screen reader hears nothing of the new one.
  useEffect(() => {
    const title = heading.current;
    if (arrived && title && !title.parentElement?.contains(document.activeElement)) title.focus();
  }, [arrived]);
  return (
    <Card>
      <h1 ref={heading} tabIndex={-1} aria-describedby={lead ? leadId : undefined} className="text-page font-medium tracking-[-0.02em] outline-none">
        {title}
      </h1>
      {lead && (
        <p id={leadId} className="mt-1 break-words text-body text-[var(--text-secondary)]">
          {lead}
        </p>
      )}
      {/* The typing area fills its 44 px box on a phone, so a touch anywhere in the box reaches it. */}
      <div className="mt-5 space-y-4 [&_input]:self-stretch">{children}</div>
      {foot && <div className="mt-5 flex justify-center gap-1.5 text-body text-[var(--text-secondary)]">{foot}</div>}
    </Card>
  );
}

/** Log in and sign up are for people who are not logged in: whoever is, or becomes so here, goes to the Dashboard.
 * Until the saved session is read, no form is drawn that would vanish again. */
export function SignedOutOnly({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (isAuthenticated) router.replace(`${AFTER_SIGN_IN}/`);
  }, [isAuthenticated, router]);

  if (!isLoading && !isAuthenticated) return children;
  return (
    <Card aria-busy="true" aria-label="Loading">
      <div className="space-y-4">
        <Skeleton className="h-7 w-2/3" />
        <Skeleton className="h-11 w-full" />
        <Skeleton className="h-11 w-full" />
      </div>
    </Card>
  );
}
