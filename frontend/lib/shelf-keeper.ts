// The product list, held once for all the pages that show stock: read when a page needs it, then once a minute while
// one does and the tab is in sight. Going to another page shows what is held at once, and reads again only when that is a
// minute old. A read that fails keeps the numbers on show; an answer that comes after a newer question is dropped.
// One keeper belongs to one account: when the account changes, a new one starts empty and the old one is stopped, so its
// numbers and its late answers reach nobody.

export interface Held<T> {
  /** null until the first answer. */
  data: T | null;
  /** The newest read failed; data, if any, is of an earlier one. */
  failed: boolean;
  /** When data was read (ms since epoch): the photo links in it live 15 minutes. */
  loadedAt: number;
}

export interface KeeperOptions<T> {
  /** null: nobody may read yet (signed out, or not approved). */
  read: (() => Promise<T>) | null;
  /** How old the list may get before it is read again, in ms. */
  every: number;
  now?: () => number;
  /** Calls back after some ms; returns how to call that off. */
  later?: (act: () => void, ms: number) => () => void;
  visible?: () => boolean;
}

/** A timer may be a little early. */
const SLACK = 1000;
/** What could not be read is asked for again this soon, however long an answer is good for. */
const RETRY_MS = 60_000;

export type ShelfKeeper<T> = ReturnType<typeof shelfKeeper<T>>;

export function shelfKeeper<T>({ read, every, now = () => Date.now(), later = timer, visible = inSight }: KeeperOptions<T>) {
  let held: Held<T> = { data: null, failed: false, loadedAt: 0 };
  let asked: number | null = null; // when the newest read began
  let running = false; // the newest read has no answer yet
  let newest = 0;
  let pages = 0; // how many need the list now
  let callOff: (() => void) | null = null;
  let stopped = false;
  const listeners = new Set<() => void>();

  const show = (next: Held<T>) => {
    held = next;
    for (const heard of [...listeners]) heard();
  };

  const span = () => (held.failed ? Math.min(every, RETRY_MS) : every);

  const wait = () => {
    callOff?.();
    callOff = pages > 0 && asked !== null && !stopped ? later(look, Math.max(0, asked + span() - now())) : null;
  };

  /** The newest read has its answer; how long that is good for sets when the next one comes. */
  const settle = (next: Held<T>) => {
    running = false;
    show(next);
    wait();
  };

  const ask = (): Promise<T | null> => {
    if (!read || stopped) return Promise.resolve(null);
    const call = ++newest;
    const mine = () => call === newest && !stopped;
    asked = now();
    running = true;
    outdated = false;
    wait();
    return read().then(
      (data) => {
        if (mine()) settle({ data, failed: false, loadedAt: now() });
        return stopped ? null : data;
      },
      () => {
        if (mine()) settle({ ...held, failed: true });
        return null;
      }
    );
  };

  let outdated = false; // something happened that the held answer does not know of
  const due = () => asked === null || outdated || now() - asked >= span() - SLACK;

  /** The minute is over, or the tab is back in sight: reads if a page needs it and it is time. */
  function look() {
    if (pages > 0 && visible() && due()) void ask();
  }

  return {
    state: () => held,
    subscribe: (heard: () => void) => {
      listeners.add(heard);
      return () => void listeners.delete(heard);
    },
    /** A page that shows stock is open; returns how to say that it closed. */
    need: () => {
      pages += 1;
      // what failed is asked for again: opening a page is asking, and its parts ask once together
      if (due() || (held.failed && !running)) void ask();
      else wait();
      let open = true;
      return () => {
        if (!open) return;
        open = false;
        pages -= 1;
        if (pages === 0) wait();
      };
    },
    look,
    /** What is held is out of date: it stays on show, and is read again now if a page needs it, else when one opens. */
    stale: () => {
      if (asked === null) return;
      outdated = true;
      look();
    },
    /** Reads now, because somebody asked; resolves to the answer, or null when it failed. */
    reload: ask,
    /** The account is gone: nothing is read, shown or answered any more. */
    stop: () => {
      stopped = true;
      callOff?.();
      callOff = null;
      held = { data: null, failed: false, loadedAt: 0 };
    },
  };
}

function timer(act: () => void, ms: number): () => void {
  const id = setTimeout(act, ms);
  return () => clearTimeout(id);
}

const inSight = () => document.visibilityState === "visible";

/** Whose numbers these are: another account, or the same one with other rights, starts from nothing. null: nobody's. */
export function shelfOwner(user: { sub: string; groups: string[] } | null, approved: boolean): string | null {
  return user && approved ? `${user.sub}|${[...user.groups].sort().join()}` : null;
}
