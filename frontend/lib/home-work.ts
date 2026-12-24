// Work somebody opened from a line of Home. Its window closes back to Home, on that line, and does not leave them on a page
// they never asked for. It lives as long as the tab: after a reload a window closes over its own page.

let line: string | null = null;

/** A line was pressed: "readings", "frames" or "alerts". */
export const leaveHome = (key: string): void => {
  line = key;
};

/** The window that line opened is closed. True: it went back to Home, and there is nothing left to do. */
export function returnHome(key: string, history: Pick<History, "back"> = window.history): boolean {
  if (line !== key) return false;
  history.back();
  return true;
}

/** Home is open again: the line somebody comes back to, once. */
export function takeLine(): string | null {
  const key = line;
  line = null;
  return key;
}
