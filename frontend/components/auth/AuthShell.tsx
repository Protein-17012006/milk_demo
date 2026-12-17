"use client";

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/lib/theme-provider";

interface AuthShellProps {
  children: React.ReactNode;
}

/** The frame of the login and register pages: the brand bar, the centred form, and the copyright line. */
export function AuthShell({ children }: AuthShellProps) {
  const { isDark, toggle } = useTheme();
  const themeLabel = isDark ? "Switch to light mode" : "Switch to dark mode";

  return (
    <div className="flex min-h-screen w-full flex-col bg-[var(--shell-bg)] text-[var(--text-primary)]">
      <header className="flex h-[60px] w-full shrink-0 items-center justify-between px-5 sm:px-8">
        <Link
          href="/"
          className="flex items-center gap-2.5 text-[var(--text-primary)] hover:opacity-90 transition-opacity"
        >
          <Image
            src="/images/logo-database.png"
            alt="Project A logo"
            width={26}
            height={26}
            className="h-[26px] w-[26px] object-contain"
            priority
          />
          <span className="text-[16px] font-medium tracking-[-0.02em]">
            Project A
          </span>
        </Link>
        <button
          type="button"
          onClick={toggle}
          data-theme-toggle
          aria-label={themeLabel}
          title={themeLabel}
          className="flex h-8 w-8 items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer"
        >
          {isDark ? (
            <Sun className="h-[16px] w-[16px]" strokeWidth={1.7} />
          ) : (
            <Moon className="h-[16px] w-[16px]" strokeWidth={1.7} />
          )}
        </button>
      </header>

      {/* Main Centered Auth Column */}
      <main className="flex flex-1 flex-col items-center justify-center px-5 py-10">
        <div className="w-full max-w-[420px]">{children}</div>
      </main>

      <footer className="w-full shrink-0 px-5 py-5">
        <p className="text-center text-[12px] text-[var(--text-muted)]">&copy; 2026 Project A, Inc.</p>
      </footer>
    </div>
  );
}
