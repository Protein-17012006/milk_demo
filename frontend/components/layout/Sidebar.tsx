"use client";

// The menu of a computer: the account at the top, the pages, then the light and dark switch and the collapse button.

import React, { useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowLeftToLine, ChevronsUpDown, Moon, Sun } from "lucide-react";
import { FOCUS } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth";
import { isNavActive } from "@/lib/sidebar-ui";
import { useTheme } from "@/lib/theme-provider";
import { AccountPanel } from "./AccountPanel";
import { NAV_ITEMS, type NavItem } from "./nav-items";

/** One sidebar link: the icon stays locked in a 32px slot so nothing moves when the bar collapses. */
function NavLink({
  href,
  label,
  icon: Icon,
  active,
  collapsed,
}: {
  href: string;
  label: string;
  icon: NavItem["icon"];
  active: boolean;
  collapsed: boolean;
}) {
  return (
    <Link
      href={href}
      title={collapsed ? label : undefined}
      aria-current={active ? "page" : undefined}
      className={`flex h-8 w-full items-center overflow-hidden rounded-lg border transition-colors duration-150 ${FOCUS} ${
        active
          ? "border-[var(--border-subtle)] bg-[var(--surface-elevated)] font-medium text-[var(--text-primary)] shadow-[0_1px_2px_rgba(0,0,0,0.03)]"
          : "border-transparent font-normal text-[var(--text-muted)] hover:bg-[var(--surface-pill)]/50 hover:text-[var(--text-primary)]"
      }`}
    >
      <span className="flex h-8 w-[30px] shrink-0 items-center justify-center">
        <Icon className="h-[16px] w-[16px]" strokeWidth={active ? 1.9 : 1.6} />
      </span>
      <span
        className={`ml-[4px] truncate whitespace-nowrap text-body transition-opacity duration-150 ${
          collapsed ? "opacity-0" : "opacity-100"
        }`}
      >
        {label}
      </span>
    </Link>
  );
}

const FOOTER_BUTTON = `flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] ${FOCUS}`;

export function Sidebar() {
  const [collapsed, setCollapsed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const { user, hasGroup } = useAuth();
  const { isDark, toggle: toggleTheme } = useTheme();
  const pathname = usePathname();
  const accountMenuRef = useRef<HTMLDivElement>(null);

  // Esc and a click outside close the account menu
  useEffect(() => {
    if (!accountMenuOpen) return;
    const outside = (e: MouseEvent) => {
      if (!accountMenuRef.current?.contains(e.target as Node)) setAccountMenuOpen(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setAccountMenuOpen(false);
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [accountMenuOpen]);

  const handleToggleCollapse = () => {
    setAccountMenuOpen(false);
    setCollapsed(!collapsed);
  };

  const links = NAV_ITEMS.filter((item) => !item.groups || hasGroup(...item.groups));
  const settings = links.filter((item) => item.href === "/settings");
  const pages = links.filter((item) => item.href !== "/settings");
  const themeLabel = isDark ? "Switch to light mode" : "Switch to dark mode";
  const link = ({ href, label, icon }: NavItem) => (
    <li key={href}>
      <NavLink href={href} label={label} icon={icon} active={isNavActive(href, pathname)} collapsed={collapsed} />
    </li>
  );

  return (
    <aside
      aria-label="Primary navigation"
      data-sidebar={collapsed ? "collapsed" : "open"}
      className={`relative flex h-full shrink-0 flex-col overflow-hidden bg-[var(--shell-bg)] text-[var(--text-primary)] transition-[width] duration-200 ease-[cubic-bezier(0.2,0,0,1)] will-change-[width] select-none max-md:hidden ${
        collapsed ? "w-[56px]" : "w-[216px]"
      }`}
    >
      {/* Top Account / Brand Section — icon stays locked at x=14px (centered in 56px) */}
      <div
        ref={accountMenuRef}
        className="relative flex h-[56px] shrink-0 items-center px-[14px]"
      >
        <Link href="/home" className={`relative h-[28px] w-[28px] shrink-0 rounded-[4px] ${FOCUS}`}>
          <Image
            src="/images/logo-database.png"
            alt="Project A logo"
            width={28}
            height={28}
            className="h-[28px] w-[28px] object-contain"
            priority
          />
        </Link>
        <button
          type="button"
          tabIndex={collapsed ? -1 : 0}
          aria-hidden={collapsed}
          aria-expanded={accountMenuOpen}
          onClick={() => setAccountMenuOpen((prev) => !prev)}
          className={`ml-[10px] flex min-w-0 flex-1 items-center justify-between gap-1 rounded-lg px-1.5 py-1 text-left transition-[opacity,background-color] duration-150 whitespace-nowrap cursor-pointer hover:bg-[var(--surface-pill)]/60 ${FOCUS} ${
            collapsed ? "pointer-events-none opacity-0" : "opacity-100"
          }`}
          title="Account options"
        >
          {user ? (
            <span className="truncate text-body font-medium text-[var(--text-primary)]">{user.email}</span>
          ) : (
            <Skeleton className="h-[14px] w-[120px]" />
          )}
          <ChevronsUpDown
            className="h-[13px] w-[13px] shrink-0 text-[var(--text-muted)]"
            strokeWidth={1.8}
          />
        </button>

        {accountMenuOpen && !collapsed && (
          <div className="absolute left-2.5 right-2.5 top-[50px] z-40 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-3 shadow-[0_8px_24px_rgba(0,0,0,0.08)] dark:shadow-[0_8px_24px_rgba(0,0,0,0.5)]">
            <AccountPanel />
          </div>
        )}
      </div>

      {/* Navigation Items — every icon stays locked in the same left slot */}
      <nav className="flex flex-1 flex-col overflow-y-auto overflow-x-hidden pt-2">
        <ul className="flex flex-col gap-[3px] px-[12px]">{pages.map(link)}</ul>

        {/* Divider before Settings */}
        <div className="mx-[14px] my-[10px] h-px bg-[var(--border-subtle)]" />

        <ul className="px-[12px]">{settings.map(link)}</ul>
      </nav>

      {/* Footer: theme toggle and collapse. Collapsed, they stack so both stay inside the 56px rail. */}
      <div
        className={`flex shrink-0 px-[12px] ${
          collapsed ? "flex-col items-start gap-1 py-2" : "h-[48px] items-center gap-1"
        }`}
      >
        <button
          type="button"
          onClick={toggleTheme}
          data-theme-toggle
          aria-label={themeLabel}
          title={themeLabel}
          className={FOOTER_BUTTON}
        >
          {isDark ? (
            <Sun className="h-[16px] w-[16px]" strokeWidth={1.7} />
          ) : (
            <Moon className="h-[16px] w-[16px]" strokeWidth={1.7} />
          )}
        </button>
        <button
          type="button"
          onClick={handleToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={FOOTER_BUTTON}
        >
          <ArrowLeftToLine
            className={`h-[16px] w-[16px] transition-transform duration-200 ease-[cubic-bezier(0.2,0,0,1)] motion-reduce:transition-none ${
              collapsed ? "rotate-180" : "rotate-0"
            }`}
            strokeWidth={1.7}
          />
        </button>
      </div>
    </aside>
  );
}
