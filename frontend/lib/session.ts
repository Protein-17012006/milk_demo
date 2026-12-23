// The saved session in this browser: waiting for it, taking back late answers, and what another tab did to it.

/** Asks, and calls `slow` when no answer came within `ms`; `done` still gets the answer whenever it comes. */
export function waitFor<T>(ask: (done: (answer: T) => void) => void, ms: number, slow: () => void, done: (answer: T) => void): void {
  const wait = setTimeout(slow, ms);
  ask((answer) => {
    clearTimeout(wait);
    done(answer);
  });
}

/**
 * An answer that came after another log in or log out: the library has already written or removed tokens for it.
 * Takes out what it wrote for an account that is not logged in, and writes the logged-in one's tokens (`held`) back.
 */
export function dropLateSession(late: { getUsername(): string; signOut(): void }, held: { getUsername(): string; cacheTokens(): void } | null): void {
  if (late.getUsername() !== held?.getUsername()) late.signOut();
  held?.cacheTokens();
}

/** What the last account saved in this browser means for a tab that shows `shown`, after another tab changed it. */
export function otherTab(shown: string | null, now: string | null): "same" | "gone" | "changed" {
  if (now === null) return "gone";
  return shown === null || now === shown ? "same" : "changed";
}

type Shown = { sub: string; email: string; groups: string[] };

/** Whether a renewed token says nothing new, so the page need not be drawn again. */
export function sameUser(a: Shown | null, b: Shown): boolean {
  return a !== null && a.sub === b.sub && a.email === b.email && a.groups.join() === b.groups.join();
}
