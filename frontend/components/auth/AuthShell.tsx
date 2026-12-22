"use client";

// The bar and the column the three public pages share.

import React from "react";
import Image from "next/image";
import Link from "next/link";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/lib/theme-provider";
import { IconButton } from "@/components/ui/Button";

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
