// The keys of the window of photos: R, W, U answer, C held lays the photo after over the one before. Never the space bar:
// it presses the button that has the focus, too, and would save an answer nobody meant.

import type { ShelfVerdict } from "./api-types";

export const ANSWERS: { id: ShelfVerdict; label: string; key: string }[] = [
  { id: "right", label: "Right", key: "R" },
  { id: "wrong", label: "Wrong", key: "W" },
  { id: "unsure", label: "Unsure", key: "U" },
];

export const COMPARE_KEY = "C";

/** The answers that can be given: none while the photos are on their way; all once they are there, or one is gone or does not
 * load; only Unsure when they cannot be read at all, so that this alert does not hold up the ones after it. */
export function openAnswers(shown: boolean, unread: boolean): ShelfVerdict[] {
  if (unread) return ["unsure"];
  return shown ? ANSWERS.map((a) => a.id) : [];
}

export interface KeyPress {
  key: string;
  code: string;
  repeat: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
}

/** The letter on the key, whatever the keyboard types with it: a Vietnamese keyboard program turns W into "ư". */
export function letterOf({ key, code }: Pick<KeyPress, "key" | "code">): string {
  if (/^[a-z]$/i.test(key)) return key.toUpperCase();
  if (key.toLowerCase() === "ư") return "W";
  return /^Key([A-Z])$/.exec(code)?.[1] ?? "";
}

/** What a key that goes down asks for; null for a key that is held, one with Ctrl, Alt or the Windows key, and while
 * somebody writes in a field. */
export function askedBy(e: KeyPress, writing: boolean): ShelfVerdict | "compare" | null {
  if (writing || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return null;
  const letter = letterOf(e);
  if (letter === COMPARE_KEY) return "compare";
  return ANSWERS.find((a) => a.key === letter)?.id ?? null;
}
