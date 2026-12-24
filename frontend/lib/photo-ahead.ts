// The photos of the next alert are asked for while the team looks at this one: one read, held until its turn comes.

/** The links in an answer live 15 minutes. */
const FRESH_MS = 10 * 60_000;

/** The change itself is gone, so asking again would say the same. */
const isGone = (error: unknown): boolean => (error as { code?: unknown } | null)?.code === "EVENT_NOT_FOUND";

export function photoAhead<T>(gone: (error: unknown) => boolean = isGone, now: () => number = Date.now) {
  let held: { id: string; at: number; read: Promise<T> } | null = null;
  return {
    /** Reads the next one, once. */
    ahead(id: string, load: () => Promise<T>): Promise<T> {
      if (held?.id !== id) held = { id, at: now(), read: load() };
      return held.read;
    },
    /** The one that was read ahead; else, or when that read failed or is old, a new read. */
    take(id: string, load: () => Promise<T>): Promise<T> {
      const h = held?.id === id && now() - held.at < FRESH_MS ? held : null;
      if (held?.id === id) held = null;
      if (!h) return load();
      return h.read.catch((error: unknown) => {
        if (gone(error)) throw error;
        return load();
      });
    },
  };
}
