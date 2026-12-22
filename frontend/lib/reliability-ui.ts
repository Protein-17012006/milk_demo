// Reliability badge of one SKU (High / Medium / Low / Not rated): labels, colours and the details text.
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

/** Pill colours (background, text) per badge. */
export const BADGE_COLORS: Record<ReliabilityBadge, string> = {
  high: "bg-[var(--success-bg)] text-[var(--success-text)]",
  medium: "bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]",
  low: "bg-[var(--danger-bg)] text-[var(--danger-text)]",
  insufficient: "bg-[var(--surface-pill)] text-[var(--text-secondary)]",
};

export function badgeLabel(badge: ReliabilityBadge): "High" | "Medium" | "Low" | "Not rated" {
  return LABELS[badge] as ReturnType<typeof badgeLabel>;
}

/** The pill's text where no column header says what it rates; a bare "Low" under a product reads as low stock.
 * Without enough samples it is "not rated": the details line and the tooltip give the counts. */
export function badgePillText(badge: ReliabilityBadge): string {
  return `Reliability: ${badge === "insufficient" ? "not rated" : LABELS[badge]}`;
}

/** Under a product's name and on each change of the shelf: "Reliability: low", small, grey, lower case. */
export const reliabilityLine = (badge: ReliabilityBadge): string => `Reliability: ${LABELS[badge].toLowerCase()}`;

/** Over a list in which no product is rated, said once instead of on every line. */
export const NONE_RATED = "Reliability: not rated yet, too few checked photos in the last 14 days.";

/** On the product's card: the badge and the numbers behind it in one sentence. Without enough samples no percent. */
export function reliabilitySentence(r: ApiReliability): string {
  const line = `${reliabilityLine(r.badge)}.`;
  const days = "in the last 14 days";
  if (r.badge === "insufficient" || r.found_right === null) {
    return r.frames === 0
      ? `${line} The team checked no photo of it ${days}.`
      : `${line} The team checked it in ${count(r.frames, "photo")} ${days}, too few to say.`;
  }
  const confused = r.confused_as ? `, often read as ${r.confused_as}` : "";
  return `${line} Found right ${Math.round(r.found_right * 100)}% of ${count(r.true_units, "unit")} in ${count(r.frames, "photo")} the team checked ${days}${confused}.`;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The details behind a badge, e.g. "found right 24% · 21 cans · 9 frames · often read as Slide Cheese 145g".
 * Without enough samples it gives only the counts: a percent over a handful of cans would say too much. */
export function reliabilityText(r: ApiReliability): string {
  const counts = [plural(r.true_units, "can", "cans"), plural(r.frames, "frame", "frames")];
  if (r.badge === "insufficient") return `Not rated yet: too few checked frames (${counts.join(", ")})`;
  const parts = r.found_right === null ? [] : [`found right ${Math.round(r.found_right * 100)}%`];
  parts.push(...counts);
  if (r.confused_as) parts.push(`often read as ${r.confused_as}`);
  return parts.join(" · ");
}
