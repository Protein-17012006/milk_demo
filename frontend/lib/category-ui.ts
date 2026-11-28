// Product categories as the SKU Master names them. The website lists whichever categories the products carry, so a
// product of a new category (imported into the SKU Master) needs no code change.

export const OTHER_CATEGORY = "Other";
export const ALL_CATEGORIES = "All Categories";

const byName = (a: string, b: string) => a.localeCompare(b);

/** A product's category: the SKU Master's, trimmed; "Other" when it has none. */
export function categoryOf(category: string | null | undefined): string {
  const name = (category ?? "").trim();
  return name || OTHER_CATEGORY;
}

/** The Category page's filter: "All", then each category its rows carry in alphabetical order, "Other" last. */
export function categoryFilterOptions(categories: Iterable<string>): string[] {
  const names = new Set(categories);
  const other = names.delete(OTHER_CATEGORY);
  return ["All", ...[...names].sort(byName), ...(other ? [OTHER_CATEGORY] : [])];
}

/** The Dashboard's category filter: "All Categories", then each SKU Master category the products carry, in
 * alphabetical order. A product without a category gives the API nothing to filter on, so it adds no choice. */
export function categoryOptionsFrom(categories: Iterable<string | null | undefined>): string[] {
  const names = new Set<string>();
  for (const category of categories) {
    const name = (category ?? "").trim();
    if (name) names.add(name);
  }
  return [ALL_CATEGORIES, ...[...names].sort(byName)];
}
