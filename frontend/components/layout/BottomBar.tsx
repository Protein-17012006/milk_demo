"use client";

// The menu of a phone: the price rail lies along the foot of the page, each page with its icon and its name under it.

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { isNavActive } from "@/lib/sidebar-ui";
import { NAV_ITEMS } from "./nav-items";
import { RailTag, useTagSlide } from "./RailTag";

export function BottomBar() {
  const { hasGroup } = useAuth();
  const pathname = usePathname();
  const menu = useTagSlide<HTMLElement>(NAV_ITEMS.find((item) => isNavActive(item.href, pathname))?.href);
  return (
    <nav
      ref={menu}
      aria-label="Primary navigation"
      className="relative isolate z-10 flex shrink-0 border-t-[1.5px] border-[var(--steel)] bg-[var(--shell-bg)] px-1 pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {NAV_ITEMS.filter((item) => !item.groups || hasGroup(...item.groups)).map(({ href, label, icon: Icon }) => {
        const active = isNavActive(href, pathname);
        return (
          // flex-auto, not equal shares: six names fit in 360 px only when the long ones get more room
          <Link
            key={href}
            href={href}
            data-page={href}
            aria-current={active ? "page" : undefined}
            // the outline is drawn inside: the edges of the screen would cut it
            className={`relative flex min-h-[54px] flex-auto flex-col items-center justify-center gap-0.5 whitespace-nowrap text-note focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-[var(--focus)] ${
              active ? "font-semibold text-[var(--text-primary)]" : "text-[var(--text-muted)]"
            }`}
          >
            {active && <RailTag className="inset-x-0 -top-[3px] bottom-1 border-t-[3px] border-t-[var(--text-primary)]" />}
            <Icon className="h-[18px] w-[18px]" strokeWidth={active ? 2 : 1.6} />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
