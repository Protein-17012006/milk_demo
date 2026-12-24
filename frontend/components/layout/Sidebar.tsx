"use client";

// The menu of a computer: the account at the top, the pages along an upright price rail, then the light and dark switch
// and the button that folds the menu. What is seldom used is drawn quietly.

import React, { useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowLeftToLine, ChevronsUpDown } from "lucide-react";
import { FOCUS } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { WallSwitch } from "@/components/ui/WallSwitch";
import { useAuth } from "@/lib/auth";
import { isNavActive } from "@/lib/sidebar-ui";
import { AccountPanel } from "./AccountPanel";
import { NAV_ITEMS, type NavItem } from "./nav-items";
import { RailTag, useTagSlide } from "./RailTag";

/** One name on the rail. The icon keeps its place when the menu folds; the tag of the open page ends on the rail. */
function NavLink({ href, label, icon: Icon, active, collapsed }: NavItem & { active: boolean; collapsed: boolean }) {
  return (
    <Link
      href={href}
      data-page={href}
      title={collapsed ? label : undefined}
      aria-current={active ? "page" : undefined}
      className={`relative flex h-9 items-center rounded-[2px] transition-colors duration-150 ${FOCUS} ${
        active ? "font-semibold text-[var(--text-primary)]" : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
      }`}
    >
      {active && <RailTag className="inset-y-0 left-0 -right-[13px] border-r-[3px] border-r-[var(--text-primary)]" />}
      <span className="flex w-7 shrink-0 items-center justify-center">
        <Icon className="h-4 w-4" strokeWidth={active ? 1.9 : 1.6} />
      </span>
      <span className={`ml-1.5 min-w-0 truncate text-body transition-opacity duration-150 ${collapsed ? "opacity-0" : "opacity-100"}`}>{label}</span>
    </Link>
  );
}

export function Sidebar() {
  const [collapsed, setCollapsed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const { user, hasGroup } = useAuth();
  const pathname = usePathname();
  const accountMenuRef = useRef<HTMLDivElement>(null);
  const menu = useTagSlide<HTMLElement>(NAV_ITEMS.find((item) => isNavActive(item.href, pathname))?.href);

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
  const link = (item: NavItem) => (
    <li key={item.href}>
      <NavLink {...item} active={isNavActive(item.href, pathname)} collapsed={collapsed} />
    </li>
  );

  return (
    <aside
      aria-label="Primary navigation"
      data-sidebar={collapsed ? "collapsed" : "open"}
      className={`relative flex h-full shrink-0 flex-col overflow-hidden bg-[var(--shell-bg)] text-[var(--text-primary)] transition-[width] duration-200 ease-[cubic-bezier(0.2,0,0,1)] will-change-[width] select-none max-md:hidden ${
        collapsed ? "w-[56px]" : "w-[208px]"
      }`}
    >
      <span data-rail aria-hidden="true" className="absolute inset-y-0 right-[7px] w-[1.5px] bg-[var(--steel)]" />

      <div ref={accountMenuRef} className="relative flex h-[60px] shrink-0 items-center pl-[10px] pr-[18px]">
        <Link href="/home" className={`relative h-[28px] w-[28px] shrink-0 rounded-[2px] ${FOCUS}`}>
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
          className={`ml-2.5 flex min-w-0 flex-1 cursor-pointer items-center justify-between gap-1 rounded-[2px] py-1 text-left text-note text-[var(--text-muted)] transition-[opacity,color] duration-150 hover:text-[var(--text-primary)] ${FOCUS} ${
            collapsed ? "pointer-events-none opacity-0" : "opacity-100"
          }`}
          title="Account options"
        >
          {user ? <span className="truncate">{user.email}</span> : <Skeleton className="h-[14px] w-[110px]" />}
          <ChevronsUpDown className="h-[13px] w-[13px] shrink-0" strokeWidth={1.8} />
        </button>

        {accountMenuOpen && !collapsed && (
          <div className="absolute left-2 right-[17px] top-[52px] z-40 rounded-[2px] border-[1.5px] border-[var(--steel)] bg-[var(--surface-elevated)] p-3">
            <AccountPanel />
          </div>
        )}
      </div>

      {/* room around the names for the outline of the keyboard, which this box would cut */}
      <nav ref={menu} className="relative isolate flex flex-1 flex-col gap-5 overflow-y-auto overflow-x-hidden py-2">
        <ul className="flex flex-col gap-0.5 pl-[10px] pr-[18px]">{pages.map(link)}</ul>
        <ul className="pl-[10px] pr-[18px]">{settings.map(link)}</ul>
      </nav>

      {/* folded, the two stand on each other so both stay beside the rail */}
      <div className={`flex shrink-0 pb-2 pl-0.5 pr-3 pt-1 ${collapsed ? "flex-col gap-1" : "items-center justify-between"}`}>
        <WallSwitch />
        <button
          type="button"
          onClick={handleToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={`flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-[8px] text-[var(--field)] transition-colors hover:text-[var(--text-primary)] ${FOCUS} ${collapsed ? "ml-1.5" : ""}`}
        >
          <ArrowLeftToLine
            className={`h-4 w-4 transition-transform duration-200 ease-[cubic-bezier(0.2,0,0,1)] motion-reduce:transition-none ${collapsed ? "rotate-180" : ""}`}
            strokeWidth={1.7}
          />
        </button>
      </div>
    </aside>
  );
}
