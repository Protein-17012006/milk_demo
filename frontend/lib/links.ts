// Addresses inside the site that carry more than a page's name.

/** The card of one product on Category. */
export const productHref = (name: string): string => `/category/?product=${encodeURIComponent(name)}`;

/** Category with the first reading to check open (the team). */
export const CHECK_HREF = "/category/?check=1";

/** The Dashboard at What changed, where alerts are confirmed. */
export const CHANGES_ID = "what-changed";
export const CHANGES_HREF = `/dashboard/#${CHANGES_ID}`;

/** The Dashboard with the first alert to confirm open (the team). */
export const ALERTS_HREF = "/dashboard/?alerts=1";

export const LABEL_HREF = "/label/";
