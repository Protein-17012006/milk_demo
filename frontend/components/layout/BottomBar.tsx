"use client";

// The menu of a phone: a bar under the page, each page with its icon and its name.

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { isNavActive } from "@/lib/sidebar-ui";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import { NAV_ITEMS } from "./nav-items";

export function BottomBar() {
  const { hasGroup } = useAuth();
  const pathname = usePathname();
  return (
    <nav
      aria-label="Primary navigation"
      className="flex shrink-0 border-t border-[var(--border-subtle)] bg-[var(--shell-bg)] pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {NAV_ITEMS.filter((item) => !item.groups || hasGroup(...item.groups)).map(({ href, label, icon: Icon }) => {
        const active = isNavActive(href, pathname);
        return (
          // flex-auto, not equal shares: six names fit in 360 px only when the long ones get more room
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`flex min-h-[52px] flex-auto flex-col items-center justify-center gap-0.5 whitespace-nowrap text-note ${FOCUS_INSIDE} ${
              active ? "font-medium text-[var(--text-primary)]" : "text-[var(--text-muted)]"
            }`}
          >
            <Icon className="h-[18px] w-[18px]" strokeWidth={active ? 2 : 1.6} />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
