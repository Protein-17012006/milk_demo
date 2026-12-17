"use client";

/** The theme provider: reads the stored choice and the system setting, and puts `.dark` on <html> for themed pages. */

import React, { createContext, useCallback, useContext, useLayoutEffect, useMemo, useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";
import {
  DARK_QUERY,
  THEME_KEY,
  followsTheme,
  parseThemeChoice,
  resolveDark,
  toggledChoice,
  type ThemeChoice,
} from "./theme";

const CHANGE_EVENT = "milk-theme-change";
// Fallback when localStorage is blocked, so toggling still works for the lifetime of the tab.
let memoryChoice: ThemeChoice | null = null;

function subscribeChoice(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}
function readChoice(): ThemeChoice {
  try {
    return parseThemeChoice(window.localStorage.getItem(THEME_KEY));
  } catch {
    return memoryChoice ?? "system";
  }
}
const choiceWhenPrerendered = (): ThemeChoice => "system";

function subscribeSystem(onChange: () => void) {
  const query = window.matchMedia(DARK_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}
const readSystemDark = () => window.matchMedia(DARK_QUERY).matches;
const systemDarkWhenPrerendered = () => false;

interface ThemeValue {
  choice: ThemeChoice;
  isDark: boolean;
  setChoice: (choice: ThemeChoice) => void;
  toggle: () => void;
}

const ThemeContext = createContext<ThemeValue | null>(null);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const choice = useSyncExternalStore(subscribeChoice, readChoice, choiceWhenPrerendered);
  const systemDark = useSyncExternalStore(subscribeSystem, readSystemDark, systemDarkWhenPrerendered);
  const isDark = resolveDark(choice, systemDark);
  const pathname = usePathname();

  // Keep <html> in step on every theme change and every navigation (the landing page never gets `.dark`).
  useLayoutEffect(() => {
    const dark = isDark && followsTheme(pathname);
    const root = document.documentElement;
    root.classList.toggle("dark", dark);
    root.style.colorScheme = dark ? "dark" : "light";
  }, [isDark, pathname]);

  const setChoice = useCallback((next: ThemeChoice) => {
    memoryChoice = next;
    try {
      if (next === "system") window.localStorage.removeItem(THEME_KEY);
      else window.localStorage.setItem(THEME_KEY, next);
    } catch {
      // Storage blocked: memoryChoice holds the choice until the page closes.
    }
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, []);

  const value = useMemo<ThemeValue>(
    () => ({ choice, isDark, setChoice, toggle: () => setChoice(toggledChoice(isDark)) }),
    [choice, isDark, setChoice],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeValue {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}
