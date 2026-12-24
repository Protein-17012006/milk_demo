// A screen that covers the whole page and is no <dialog> makes the rest of the page inert itself: Tab cannot leave it,
// and nothing behind it takes a key or a click.

/** Makes every one of `parts` inert but `kept`; returns what gives them back as they were. */
export function inertOthers<T extends { inert: boolean }>(parts: Iterable<T>, kept: T | null): () => void {
  const made = [...parts].filter((part) => part !== kept && !part.inert);
  for (const part of made) part.inert = true;
  return () => {
    for (const part of made) part.inert = false;
  };
}
