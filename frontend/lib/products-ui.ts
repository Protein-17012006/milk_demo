// Which filters a list of products needs.

/** A Store filter with a single store filters nothing. */
export function showStoreFilter(storeCount: number): boolean {
  return storeCount > 1;
}
