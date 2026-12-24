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

/** Said once of a list in which no product is rated. */
export const NONE_RATED = `${NAME}: not rated yet, too few checked photos in the last 14 days.`;

/** Once under a list: "Count reliability: low for 3 products, high for 1, not rated for 1. A product's card says why." In
 * some rows only, it was read as if the others could be trusted. null where the backend rates nothing. */
export function listReliability(badges: (ReliabilityBadge | null | undefined)[]): string | null {
  const rated = badges.filter((b): b is ReliabilityBadge => Boolean(b));
  if (rated.length === 0) return null;
  if (rated.every((b) => b === "insufficient")) return NONE_RATED;
  const parts = (["low", "medium", "high", "insufficient"] as const)
    .map((badge) => ({ word: LABELS[badge].toLowerCase(), n: rated.filter((b) => b === badge).length }))
    .filter((p) => p.n > 0);
  const said = parts.length === 1 && rated.length > 1 ? `${parts[0].word} for all ${rated.length} products` : parts.map(({ word, n }, i) => `${word} for ${i === 0 ? count(n, "product") : n}`).join(", ");
  return `${NAME}: ${said}. A product's card says why.`;
}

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
