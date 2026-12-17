"use client";

import React, { useEffect, useRef, useState, useSyncExternalStore } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Home,
  PieChart,
  Box,
  Gauge,
  Tag,
  Settings,
  ChevronsUpDown,
  ArrowLeftToLine,
  LogIn,
  LogOut,
  Moon,
  Sun,
  UserPlus,
} from "lucide-react";
import { useAuth, type CognitoGroup } from "@/lib/auth";
import { NARROW_QUERY, isCollapsed, isNavActive } from "@/lib/sidebar-ui";
import { useTheme } from "@/lib/theme-provider";

export type NavItemId = "home" | "dashboard" | "category" | "model" | "label" | "settings";

type NavIcon = React.ComponentType<{ className?: string; strokeWidth?: number }>;

const PRIMARY_NAV_ITEMS: {
  id: NavItemId;
  label: string;
  href: string;
  icon: NavIcon;
  /** Only these groups see the item; none means everyone. */
  groups?: CognitoGroup[];
}[] = [
  { id: "home", label: "Home", href: "/home", icon: Home },
  { id: "dashboard", label: "Dashboard", href: "/dashboard", icon: PieChart },
  { id: "category", label: "Category", href: "/category", icon: Box },
  { id: "model", label: "Model", href: "/model", icon: Gauge, groups: ["team_admin", "field_team"] },
  { id: "label", label: "Label", href: "/label", icon: Tag, groups: ["team_admin", "field_team"] },
];

function subscribeNarrow(onChange: () => void) {
  const query = window.matchMedia(NARROW_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}
const readNarrow = () => window.matchMedia(NARROW_QUERY).matches;
// The prerendered page has no screen: it is drawn wide, and the CSS below narrows it on a phone before React starts.
const narrowWhenPrerendered = () => false;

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
  icon: NavIcon;
  active: boolean;
  collapsed: boolean;
}) {
  return (
    <Link
      href={href}
      title={collapsed ? label : undefined}
      aria-current={active ? "page" : undefined}
      className={`flex h-8 w-full items-center overflow-hidden rounded-lg border transition-colors duration-150 ${
        active
          ? "border-[var(--border-subtle)] bg-[var(--surface-elevated)] font-medium text-[var(--text-primary)] shadow-[0_1px_2px_rgba(0,0,0,0.03)]"
          : "border-transparent font-normal text-[var(--text-muted)] hover:bg-[var(--surface-pill)]/50 hover:text-[var(--text-primary)]"
      }`}
    >
      <span className="flex h-8 w-[30px] shrink-0 items-center justify-center">
        <Icon className="h-[16px] w-[16px]" strokeWidth={active ? 1.9 : 1.6} />
      </span>
      <span
        className={`ml-[4px] truncate whitespace-nowrap text-[13.5px] transition-opacity duration-150 ${
          collapsed ? "opacity-0" : "opacity-100"
        }`}
      >
        {label}
      </span>
    </Link>
  );
}

const FOOTER_BUTTON =
  "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer";

export function Sidebar() {
  // null until the user presses the collapse button; from then on their choice wins over the screen width.
  const [choice, setChoice] = useState<boolean | null>(null);
  const narrow = useSyncExternalStore(subscribeNarrow, readNarrow, narrowWhenPrerendered);
  const collapsed = isCollapsed(choice, narrow);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const { user, isAuthenticated, signOut, hasGroup } = useAuth();
  const { isDark, toggle: toggleTheme } = useTheme();
  const pathname = usePathname();
  const accountMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (
        accountMenuRef.current &&
        !accountMenuRef.current.contains(e.target as Node)
      ) {
        setAccountMenuOpen(false);
      }
    }
    if (accountMenuOpen) {
      document.addEventListener("mousedown", handleOutside);
    }
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [accountMenuOpen]);

  const handleToggleCollapse = () => {
    setAccountMenuOpen(false);
    setChoice(!collapsed);
  };

  const settingsActive = isNavActive("/settings", pathname);
  // Until the user chooses, the width also follows the screen in CSS, so a phone never shows the wide bar first.
  const widthClass =
    choice === null ? "w-[216px] max-md:w-[56px]" : collapsed ? "w-[56px]" : "w-[216px]";
  const themeLabel = isDark ? "Switch to light mode" : "Switch to dark mode";

  return (
    <aside
      aria-label="Primary navigation"
      data-sidebar={collapsed ? "collapsed" : "open"}
      className={`relative flex h-full shrink-0 flex-col overflow-hidden bg-[var(--shell-bg)] text-[var(--text-primary)] transition-[width] duration-200 ease-[cubic-bezier(0.2,0,0,1)] will-change-[width] select-none ${widthClass}`}
    >
      {/* Top Account / Brand Section — icon stays locked at x=14px (centered in 56px) */}
      <div
        ref={accountMenuRef}
        className="relative flex h-[56px] shrink-0 items-center px-[14px]"
      >
        <Link href="/home" className="relative h-[28px] w-[28px] shrink-0">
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
          className={`ml-[10px] flex min-w-0 flex-1 items-center justify-between gap-1 rounded-lg px-1.5 py-1 text-left transition-[opacity,background-color] duration-150 whitespace-nowrap cursor-pointer hover:bg-[var(--surface-pill)]/60 ${
            collapsed ? "pointer-events-none opacity-0" : "opacity-100"
          }`}
          title="Account options"
        >
          <span className="truncate text-[12.5px] font-medium text-[var(--text-primary)]">
            {isAuthenticated && user?.email ? user.email : "Not signed in"}
          </span>
          <ChevronsUpDown
            className="h-[13px] w-[13px] shrink-0 text-[var(--text-muted)]"
            strokeWidth={1.8}
          />
        </button>

        {accountMenuOpen && !collapsed && (
          <div className="absolute left-2.5 right-2.5 top-[50px] z-40 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-1 shadow-[0_8px_24px_rgba(0,0,0,0.08)] dark:shadow-[0_8px_24px_rgba(0,0,0,0.5)]">
            {isAuthenticated && user ? (
              <>
                <div className="border-b border-[var(--border-subtle)] px-2.5 py-1.5">
                  <p className="truncate text-[11.5px] font-medium text-[var(--text-primary)]">
                    {user.email}
                  </p>
                  <p className="mt-0.5 text-[10.5px] font-medium text-[var(--cta-soft-text)]">
                    {user.groups.length > 0
                      ? user.groups.join(", ")
                      : "Waiting for approval"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setAccountMenuOpen(false);
                    signOut();
                  }}
                  className="mt-0.5 flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[12.5px] font-medium text-[var(--danger-text)] hover:bg-[var(--danger-bg)] cursor-pointer"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Sign out</span>
                </button>
              </>
            ) : (
              <>
                <Link
                  href="/login"
                  onClick={() => setAccountMenuOpen(false)}
                  className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                >
                  <LogIn className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                  <span>Log in</span>
                </Link>
                <Link
                  href="/register"
                  onClick={() => setAccountMenuOpen(false)}
                  className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                >
                  <UserPlus className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                  <span>Sign up</span>
                </Link>
              </>
            )}
          </div>
        )}
      </div>

      {/* Navigation Items — every icon stays locked in the same left slot */}
      <nav className="flex flex-1 flex-col overflow-y-auto overflow-x-hidden pt-2">
        <ul className="flex flex-col gap-[3px] px-[12px]">
          {PRIMARY_NAV_ITEMS.filter((item) => !item.groups || hasGroup(...item.groups)).map((item) => (
            <li key={item.id}>
              <NavLink
                href={item.href}
                label={item.label}
                icon={item.icon}
                active={isNavActive(item.href, pathname)}
                collapsed={collapsed}
              />
            </li>
          ))}
        </ul>

        {/* Divider before Settings */}
        <div className="mx-[14px] my-[10px] h-px bg-[var(--border-subtle)]" />

        <div className="px-[12px]">
          <NavLink
            href="/settings"
            label="Settings"
            icon={Settings}
            active={settingsActive}
            collapsed={collapsed}
          />
        </div>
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
            className={`h-[16px] w-[16px] transition-transform duration-200 ease-[cubic-bezier(0.2,0,0,1)] ${
              collapsed ? "rotate-180" : "rotate-0"
            }`}
            strokeWidth={1.7}
          />
        </button>
      </div>
    </aside>
  );
}
