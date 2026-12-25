// The words of the team admin's part of the Label page: frames labelled under an older rule wait for "Relabel".

import { count } from "./format.ts";

/** null with none, or while it is not known. */
export function oldRuleText(frames: number | undefined): string | null {
  if (!frames) return null;
  return `${count(frames, "frame")} ${frames === 1 ? "was" : "were"} labelled before rule B.`;
}
