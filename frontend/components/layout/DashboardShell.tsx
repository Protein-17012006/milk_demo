"use client";

// The frame of every signed-in page: the sidebar on a computer, a bar at the bottom on a phone. Signed out it leads to
// the login page; an account not approved yet gets one panel in place of every page.

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { shellState } from "@/lib/shell-ui";
import { ShelfProvider } from "@/lib/use-shelf";
import { BottomBar } from "./BottomBar";
import { Sidebar } from "./Sidebar";
import { WaitingPanel } from "./WaitingPanel";

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { isLoading, isAuthenticated, isApproved } = useAuth();
  const state = shellState({ isLoading, isAuthenticated, isApproved });
  const toLogin = state === "to-login";

  // Signed out, every page would be empty: go to the login page instead.
  useEffect(() => {
    if (toLogin) router.replace("/login");
  }, [toLogin, router]);

  if (toLogin) {
    return <div className="h-dvh w-full bg-[var(--shell-bg)]" aria-busy="true" />;
  }

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-[var(--shell-bg)] text-[var(--text-primary)] md:flex-row">
      <Sidebar />
      {/* Polar's inset canvas: a rounded, hairline-bordered panel on the shell; full-bleed on a phone. */}
      {/* relative: a label hidden for readers stands inside this box, or it would make the whole page longer than the screen */}
      <main className="relative min-h-0 min-w-0 flex-1 overflow-y-auto bg-[var(--canvas-bg)] md:my-2 md:mr-2 md:rounded-2xl md:border md:border-[var(--border-subtle)] md:shadow-[0_1px_2px_rgba(23,34,44,0.02)]">
        {state === "waiting" ? <WaitingPanel /> : <ShelfProvider>{children}</ShelfProvider>}
      </main>
      <BottomBar />
    </div>
  );
}
