// The light/dark theme of the signed-in pages: what is stored, what it resolves to, and which pages follow it.

export type ThemeChoice = "light" | "dark" | "system";

/** The localStorage key that holds the user's choice. */
export const THEME_KEY = "milk-theme";

/** The media query that says the operating system prefers dark. */
export const DARK_QUERY = "(prefers-color-scheme: dark)";

/** Anything stored that is not a known choice (nothing, an old value, a typo) means "follow the system". */
export function parseThemeChoice(raw: string | null | undefined): ThemeChoice {
  return raw === "light" || raw === "dark" ? raw : "system";
}

/** Whether the page is drawn dark: the user's choice wins, "system" follows the operating system. */
export function resolveDark(choice: ThemeChoice, systemDark: boolean): boolean {
  return choice === "system" ? systemDark : choice === "dark";
}

/** The landing page "/" keeps its own fixed colours; every other page follows the theme. */
export function followsTheme(pathname: string | null | undefined): boolean {
  return !!pathname && pathname !== "/";
}

/** The toggle button flips what is shown now, and stores that as an explicit choice. */
export function toggledChoice(isDark: boolean): ThemeChoice {
  return isDark ? "light" : "dark";
}

/** Runs in <head> before the first paint, so a dark page never flashes white. Mirrors the rules above. */
export const THEME_INIT_SCRIPT = `(function(){try{var p=location.pathname;if(!p||p==="/")return;var t=localStorage.getItem("${THEME_KEY}");var d=t==="dark"||(t!=="light"&&window.matchMedia("${DARK_QUERY}").matches);if(d){document.documentElement.classList.add("dark");document.documentElement.style.colorScheme="dark";}}catch(e){}})();`;
