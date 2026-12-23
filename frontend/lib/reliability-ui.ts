// Reliability badge of one SKU (High / Medium / Low / Not rated): labels and sentences.
// The badge is worked out by the backend from the labelled scoring frames of the last 14 days
// (docs/superpowers/specs/2026-11-24-reliability-design.md, 1.3); this file only says it in words.

import type { ApiReliability, ReliabilityBadge } from "./api-types";
import { count } from "./format.ts";

const LABELS: Record<ReliabilityBadge, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
  insufficient: "Not rated",
};

/** Under a product's name and on each change of the shelf: "Reliability: low", small, grey, lower case. */
export const reliabilityLine = (badge: ReliabilityBadge): string => `Reliability: ${LABELS[badge].toLowerCase()}`;

/** Said once above a list in which no product is rated. */
export const NONE_RATED = "Reliability: not rated yet, too few checked photos in the last 14 days.";

/** On the product's card: the badge and the numbers behind it in one sentence. Without enough samples no percent. */
export function reliabilitySentence(r: ApiReliability): string {
  const line = `${reliabilityLine(r.badge)}.`;
  const days = "in the last 14 days";
  if (r.badge === "insufficient" || r.found_right === null) {
    return r.frames === 0
      ? `${line} No photo of it was checked ${days}.`
      : `${line} It was checked in ${count(r.frames, "photo")} ${days}, too few to say.`;
  }
  const confused = r.confused_as ? `, often read as ${r.confused_as}` : "";
  return `${line} Found right ${Math.round(r.found_right * 100)}% of ${count(r.true_units, "unit")} in ${count(r.frames, "photo")} checked ${days}${confused}.`;
}
