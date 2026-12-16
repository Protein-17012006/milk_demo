/**
 * What the Model page and the label studio still share about labelling: the keys that pick a flavour, the rule a
 * save is stored under, and which done frames "Relabel them" opens. The labelling itself lives in the studio
 * (components/label/LabelStudio.tsx, lib/label-studio.ts).
 */

import type { ApiAuditListItem } from "./api-types";

/** The keys that pick a flavour for a box without a suggestion: the n-th key picks its n-th look-alike. */
export const FLAVOUR_KEYS: readonly string[] = ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"];

/** What relabelQueue reads of an item of GET /model/audits. */
export type RelabelCandidate = Pick<
  ApiAuditListItem,
  "audit_id" | "capture_timestamp" | "purpose" | "status" | "label_rule"
>;

/** The labelling rule a save stores (backend LABEL_RULE). A (24/11): Slide cans on the display's top tray.
 * B (25/11): every unit of the store's shelf plan whose face, lid or top shows, so the TH packs too. */
export const CURRENT_LABEL_RULE = "B";

/** The frames "Relabel them" opens in the studio: done scoring frames labelled under an older rule (label_rule is
 * not CURRENT_LABEL_RULE), oldest first. GET /model/audits?old_rule=1 lists only these; the filter keeps the studio
 * to them anyway. The studio loads each frame's saved answers, and Save stores it under the current rule. */
export function relabelQueue(items: RelabelCandidate[]): string[] {
  return items
    .filter((a) => a.status === "done" && a.purpose === "scoring" && a.label_rule !== CURRENT_LABEL_RULE)
    .sort((a, b) => a.capture_timestamp.localeCompare(b.capture_timestamp))
    .map((a) => a.audit_id);
}
