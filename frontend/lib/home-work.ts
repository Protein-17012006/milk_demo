// Work somebody opened from a line of Home. Its window closes back to Home, on that line, and does not leave them on a page
// they never asked for. It lives as long as the tab: after a reload a window closes over its own page.

let from: string | null = null; // the line whose window goes back to Home, also when Forward opens it again
let line: string | null = null; // the line the keyboard comes back to
let going = false; // on the way back: a second Esc or press must not go back once more

/** A line was pressed: "readings", "frames" or "alerts". */
export const leaveHome = (key: string): void => {
  from = line = key;
  going = false;
};

/** The window that line opened is closed. True: it goes back to Home, and there is nothing left to do. steps: how many places
 * of the history lie over Home. */
export function returnHome(key: string, steps = 1, history: Pick<History, "go"> = window.history): boolean {
  if (from !== key) return false;
  if (!going) history.go(-steps);
  going = true;
  line = key;
  return true;
}

/** Home is open again: the line somebody comes back to, once. */
export function takeLine(): string | null {
  const key = line;
  line = null;
  going = false;
  return key;
}
