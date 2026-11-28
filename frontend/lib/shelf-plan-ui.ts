// Shelf plan editor (Settings). A product counts on the plan from the moment the plan is saved: if the camera has
// not read it, it shows as out of stock from then on (as the TH packs did on 24-25/11, before the model could see
// them).

/** The chosen products the camera has not seen clearly in the last 7 days (not in the plan's suggestion), sorted. */
export function notSeenChosen(chosen: Iterable<string>, seen: ReadonlySet<string>): string[] {
  return [...chosen].filter((sku) => !seen.has(sku)).sort((a, b) => a.localeCompare(b));
}
