// Each window that opens over a page takes a place in the browser's history, so Back, and the gesture of a phone that means
// it, closes the window on top and leaves the page where it is. A window closed in another way gives its place back. A place
// whose window is gone (a reload, or Forward after it was closed) is left again at once: it would be a Back that does nothing.

interface Place {
  id: number;
  close: () => void;
}

export interface Tab {
  readonly state: unknown;
  pushState: (data: unknown, unused: string) => void;
  back: () => void;
}

const placeOf = (state: unknown) => (state as { window?: number } | null)?.window;

/** last: the number places are counted from, higher than any of an earlier load of the page. */
export function windowPlaces(history: Tab, last = 0) {
  const open: Place[] = []; // the newest last
  let leaving = 0; // places on their way back: the browser tells of each, and it closes nothing
  const waiting: (() => void)[] = []; // what has to happen once they are all behind
  const here = () => placeOf(history.state);
  const leave = () => {
    leaving += 1;
    history.back();
  };

  return {
    /** A window opened; returns what to do when it is taken away. */
    take: (close: () => void): (() => void) => {
      const own: Place = { id: ++last, close };
      open.push(own);
      history.pushState({ ...(history.state as object | null), window: own.id }, "");
      return () => {
        const at = open.indexOf(own);
        if (at === -1) return; // Back has closed it
        open.splice(at, 1);
        // gone with its page, or a window over it closes in the same moment: the place on top is not this one's
        if (here() === own.id) leave();
      };
    },
    /** The browser went to another place, back or forward. */
    moved: () => {
      const at = here();
      if (leaving > 0) leaving -= 1;
      else while (open.length > 0 && open[open.length - 1].id > (at ?? 0)) open.pop()?.close();
      if (at !== undefined && !open.some((p) => p.id === at)) leave();
      if (leaving === 0) waiting.splice(0).forEach((act) => act());
    },
    /** Runs at once, or when the last place being left is behind. A way to another page taken before that would be undone. */
    after: (act: () => void): void => {
      if (leaving === 0) act();
      else waiting.push(act);
    },
    /** The page was loaded at the place of a window that went with the load before. */
    leave,
  };
}

let places: ReturnType<typeof windowPlaces> | null = null;

function ownPlaces() {
  if (!places) {
    places = windowPlaces(window.history, Date.now());
    window.addEventListener("popstate", places.moved);
  }
  return places;
}

/** The places of this tab. */
export const takePlace = (close: () => void): (() => void) => ownPlaces().take(close);

/** Runs when the windows that are going have given their places back. */
export const afterLeaving = (act: () => void): void => ownPlaces().after(act);

/** The browser stands at the place of a window. */
export const atPlace = (): boolean => placeOf(window.history.state) !== undefined;

// read before the router writes a state of its own over it
let loadedAt = typeof window === "undefined" ? undefined : placeOf(window.history.state);

/** Once, when the frame of the pages is there. */
export function leaveOldPlace(): void {
  if (loadedAt === undefined) return;
  loadedAt = undefined;
  ownPlaces().leave();
}
