"use client";

import React, { createContext, useContext, useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AlertTriangle } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { WAITING_TEXT, shellState } from "@/lib/shell-ui";
import { Sidebar } from "./Sidebar";

interface DashboardShellProps {
  children: React.ReactNode;
}

const AUTH_PATHS = ["/login", "/register"];

// Prevents duplicate sidebars if a stale dev HMR root layout wraps a route-group layout
const InsideDashboardShellContext = createContext(false);

export function DashboardShell({ children }: DashboardShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const isAlreadyInsideShell = useContext(InsideDashboardShellContext);
  const { user, isLoading, isAuthenticated, isApproved } = useAuth();

  const passThrough =
    isAlreadyInsideShell || AUTH_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  const state = shellState({ isLoading, isAuthenticated, isApproved });
  const toLogin = !passThrough && state === "to-login";

  // Signed out, every page would be empty: go to the login page instead.
  useEffect(() => {
    if (toLogin) router.replace("/login");
  }, [toLogin, router]);

  if (passThrough) {
    return <>{children}</>;
  }
  if (toLogin) {
    return <div className="h-screen w-full bg-[var(--shell-bg)]" aria-busy="true" />;
  }

  return (
    <InsideDashboardShellContext.Provider value={true}>
      <div className="flex h-screen w-full overflow-hidden bg-[var(--shell-bg)] text-[var(--text-primary)]">
        <Sidebar />
        {/* Polar's inset canvas: a rounded, hairline-bordered panel on the shell; full-bleed on a phone. */}
        <main className="my-2 mr-2 min-w-0 flex-1 overflow-y-auto rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] shadow-[0_1px_2px_rgba(0,0,0,0.02)] max-md:m-0 max-md:rounded-none max-md:border-y-0 max-md:border-r-0">
          {state === "waiting" && (
            <div
              data-waiting-banner
              role="status"
              className="flex flex-wrap items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-5 py-2.5 text-[12.5px] text-[var(--cta-soft-text)]"
            >
              <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--cta-bg)]" />
              <span>
                Signed in as <strong>{user?.email}</strong>. {WAITING_TEXT}
              </span>
            </div>
          )}

          {children}
        </main>
      </div>
    </InsideDashboardShellContext.Provider>
  );
}
