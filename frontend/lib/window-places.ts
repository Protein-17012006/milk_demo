// Each window that opens over a page takes a place in the browser's history, so Back, and the gesture of a phone that means
// it, closes the window on top and leaves the page where it is. A window closed in another way gives its place back.

interface Place {
  id: number;
  close: () => void;
}

export interface Tab {
  readonly state: unknown;
  pushState: (data: unknown, unused: string) => void;
  back: () => void;
}

export function windowPlaces(history: Tab) {
  const open: Place[] = []; // the newest last
  let last = 0;
  let leaving = 0; // places on their way back: the browser tells of each, and it closes nothing
  const here = () => (history.state as { window?: number } | null)?.window;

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
        if (here() !== own.id) return;
        leaving += 1;
        history.back();
      };
    },
    /** The browser went to another place. */
    moved: () => {
      if (leaving > 0) leaving -= 1;
      else open.pop()?.close();
    },
  };
}

let places: ReturnType<typeof windowPlaces> | null = null;

/** The places of this tab. */
export function takePlace(close: () => void): () => void {
  if (!places) {
    const own = windowPlaces(window.history);
    window.addEventListener("popstate", own.moved);
    places = own;
  }
  return places.take(close);
}
