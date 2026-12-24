// Addresses inside the site that carry more than a page's name.

/** The card of one product on Category. */
export const productHref = (name: string): string => `/category/?product=${encodeURIComponent(name)}`;

/** The shelf on Home and the Dashboard: where the way past the menu leads. */
export const SHELF_ID = "shelf";
/** The Dashboard's two day columns; older links lead here. */
export const CHANGES_ID = "what-changed";

/** Label with the first alert to review open (the team). */
export const ALERTS_HREF = "/label/?alerts=1";

export const LABEL_HREF = "/label/";
