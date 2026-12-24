// Addresses inside the site that carry more than a page's name.

/** The card of one product on Category. */
export const productHref = (name: string): string => `/category/?product=${encodeURIComponent(name)}`;

/** Category with the first reading to check open (the team). */
export const CHECK_HREF = "/category/?check=1";

/** The shelf on Home and the Dashboard: where the way past the menu leads. */
export const SHELF_ID = "shelf";
/** The Dashboard's two day columns; older links lead here. */
export const CHANGES_ID = "what-changed";

/** The Dashboard with the first alert to confirm open (the team). */
export const ALERTS_HREF = "/dashboard/?alerts=1";

export const LABEL_HREF = "/label/";
