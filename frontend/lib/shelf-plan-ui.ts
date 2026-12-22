// Shelf plan of a store (Settings): how its products are grouped, what to warn about and what to send. A product
// counts on the plan from the moment the plan is saved: if the camera has not read it, it shows as out of stock from
// then on (as the TH packs did on 24-25/11, before the model could see them).

export type PlanProduct = {
  sku_id: string;
  sku_name: string;
  brand?: string | null;
  subcategory?: string | null;
  category?: string | null;
  in_sku_master?: boolean; // false: the server refuses to plan it
};

const byName = (a: PlanProduct, b: PlanProduct) => a.sku_name.localeCompare(b.sku_name);

/** Products by product line, "Slide · Potato Crisps": lines A to Z, products A to Z inside one. */
export function planLines(products: PlanProduct[]): { label: string; products: PlanProduct[] }[] {
  const lines = new Map<string, PlanProduct[]>();
  for (const p of products) {
    const label = [p.brand, p.subcategory || p.category].filter(Boolean).join(" · ") || "Other";
    lines.set(label, [...(lines.get(label) ?? []), p]);
  }
  return [...lines.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([label, inLine]) => ({ label, products: inLine.sort(byName) }));
}

/** The plan in force, what else was seen lately, and the rest. A code the product list does not have stands under
 * its own name, not imported: the camera counts it, or the plan still holds it. */
export function planGroups(
  products: PlanProduct[],
  plan: { expected_skus: string[]; suggested: { sku_id: string }[] }
): { onPlan: PlanProduct[]; seen: PlanProduct[]; other: PlanProduct[] } {
  const planned = new Set(plan.expected_skus);
  const suggested = new Set(plan.suggested.map((s) => s.sku_id));
  const byId = new Map(products.map((p) => [p.sku_id, p]));
  const named = (sku: string): PlanProduct => byId.get(sku) ?? { sku_id: sku, sku_name: sku, in_sku_master: false };
  return {
    onPlan: [...planned].map(named).sort(byName),
    seen: [...suggested].filter((sku) => !planned.has(sku)).map(named).sort(byName),
    other: products.filter((p) => !planned.has(p.sku_id) && !suggested.has(p.sku_id)).sort(byName),
  };
}

/** The codes of the groups that are not in the SKU master. */
export function notImported(groups: ReturnType<typeof planGroups>): Set<string> {
  const all = [...groups.onPlan, ...groups.seen, ...groups.other];
  return new Set(all.filter((p) => p.in_sku_master === false).map((p) => p.sku_id));
}

/** Newly ticked products the camera has not seen in 7 days. When it saw nothing at all it is off, and that says
 * nothing about any one product. */
export function notSeenTicked(
  ticked: Iterable<string>,
  savedSkus: Iterable<string>,
  suggested: Iterable<string>
): string[] {
  const seen = new Set(suggested);
  if (seen.size === 0) return [];
  const saved = new Set(savedSkus);
  return [...ticked].filter((sku) => !seen.has(sku) && !saved.has(sku)).sort((a, b) => a.localeCompare(b));
}

/** The products part of a save. opened: the plan as the editor found it. Ticks left as they were are not sent, so an
 * automatic list stays automatic. locked codes are never sent. An empty list is never sent either: a store on the
 * automatic list saves its hours only, and a saved plan is not wiped. */
export function planToSave(
  ticked: Iterable<string>,
  opened: { skus: string[]; source: "saved" | "suggested" },
  locked: ReadonlySet<string> = new Set()
): { body: { expected_skus?: string[] }; problem: string | null } {
  const skus = [...ticked];
  const before = new Set(opened.skus);
  if (skus.length === before.size && skus.every((sku) => before.has(sku))) return { body: {}, problem: null };
  const sent = skus.filter((sku) => !locked.has(sku));
  if (sent.length > 0) return { body: { expected_skus: sent }, problem: null };
  return { body: {}, problem: opened.source === "saved" ? "Choose at least one product." : null };
}

const ERRORS: Record<string, string> = {
  INVALID_HOURS: "The store has to close after it opens.",
  UNKNOWN_SKU: "One of these products is not in the product list any more. Load the page again.",
  NOTHING_SEEN: "Choose at least one product.",
};

/** A refused save in words; message is what the API said. */
export const planError = (code: string, message: string): string => ERRORS[code] ?? message;

// "đ" is a letter of its own, so taking the marks off does not turn it into "d"
const plain = (text: string) =>
  text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/đ/g, "d");

/** Every word of the query is in the name; case and Vietnamese marks do not count. */
export function planMatches(name: string, query: string): boolean {
  const hay = plain(name);
  return plain(query).split(/\s+/).every((word) => hay.includes(word));
}

/** The server answers a missing time as if the hours were the wrong way round, so it is not asked. */
export const hoursProblem = (open: string, close: string): string | null =>
  open && close ? null : "Set both the opening and the closing time.";
