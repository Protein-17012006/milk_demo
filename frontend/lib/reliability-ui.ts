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

/** The one place that names it. "Reliability" alone was read as the quality of the goods; it is about the count. */
const NAME = "Count reliability";

/** Under a product's name: "Count reliability: low", small, grey, lower case. */
export const reliabilityLine = (badge: ReliabilityBadge): string => `${NAME}: ${LABELS[badge].toLowerCase()}`;

/** Said once above a list in which no product is rated. */
export const NONE_RATED = `${NAME}: not rated yet, too few checked photos in the last 14 days.`;

/** On the product's card: the badge and what it was made of, in plain words. Without enough samples no percent. */
export function reliabilitySentence(r: ApiReliability): string {
  const line = `${reliabilityLine(r.badge)}.`;
  const days = "in the last 14 days";
  if (r.badge === "insufficient" || r.found_right === null) {
    return r.frames === 0
      ? `${line} Nobody checked a photo of it ${days}.`
      : `${line} People checked ${count(r.frames, "photo")} of it ${days}, too few to say.`;
  }
  const confused = r.confused_as ? ` Mostly mixed up with ${r.confused_as}.` : "";
  return `${line} In ${count(r.frames, "photo")} that people checked ${days}, the camera found ${Math.round(r.found_right * 100)}% of the ${count(r.true_units, "unit")}.${confused}`;
}
