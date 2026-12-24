"use client";

// The frame of every signed-in page: the menu beside the page on a computer and under it on a phone, and the one read of
// the product list the pages share. Signed out it leads to the login page; an account not approved yet gets one panel in place of every page.

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { shellState } from "@/lib/shell-ui";
import { ShelfProvider } from "@/lib/use-shelf";
import { afterLeaving, leaveOldPlace } from "@/lib/window-places";
import { BottomBar } from "./BottomBar";
import { Sidebar } from "./Sidebar";
import { PAGE_ID, SkipLink } from "./SkipLink";
import { WaitingPanel } from "./WaitingPanel";

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { isLoading, isAuthenticated, isApproved } = useAuth();
  const state = shellState({ isLoading, isAuthenticated, isApproved });
  const toLogin = state === "to-login";

  // Signed out, every page would be empty: go to the login page instead. A window open over the page goes with it and gives
  // its place in the history back first: going back after the login page was asked for would undo it.
  useEffect(() => {
    if (toLogin) afterLeaving(() => router.replace("/login"));
  }, [toLogin, router]);
  useEffect(leaveOldPlace, []);

  if (toLogin) {
    return <div className="h-dvh w-full bg-[var(--shell-bg)]" aria-busy="true" />;
  }

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-[var(--shell-bg)] text-[var(--text-primary)] md:flex-row">
      <SkipLink />
      <Sidebar />
      {/* the page is a rounded sheet on the window's ground; on a phone it fills the screen */}
      {/* relative: a label hidden for readers stands inside this box, or it would make the whole page longer than the screen */}
      <main id={PAGE_ID} tabIndex={-1} className="relative min-h-0 min-w-0 flex-1 overflow-y-auto bg-[var(--canvas-bg)] outline-none md:my-2 md:mr-2 md:rounded-2xl md:border md:border-[var(--border-subtle)] md:shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
        {state === "waiting" ? <WaitingPanel /> : <ShelfProvider>{children}</ShelfProvider>}
      </main>
      <BottomBar />
    </div>
  );
}
