// Pure helpers and types for the Cloudflare-inspired Home page.
// Zero runtime React/Next imports so Node can unit-test this module directly.

import type { ApiDisplayStatus, ApiKpiResponse, ApiProduct, ApiStore, TrendMetric } from "./api-types";
import { WAITING_TEXT } from "./shell-ui.ts";

export interface HomeSearchProduct {
  id: string;
  name: string;
  sku: string;
  manufacturer: string;
  brand: string;
  category: string;
  packType: "bottle" | "box";
  units: number;
  /** The product's place is not in the camera's view: units is the last reading there, not today's stock. */
  notInView?: boolean;
  /** How the backend says its stock stands (OOS, LOW, IN_STOCK, NOT_IN_VIEW); null off the shelf plan. */
  stockStatus?: ApiProduct["stock_status"];
  confidence: number;
  isFlagged: boolean;
  storesActive: number;
  storesTotal: number;
}

export interface HomeSearchPageItem {
  id: string;
  section: string;
  title: string;
  subtitle: string;
  href: string;
  requiresTeamRole?: boolean;
  /** The subtitle a viewer reads, when the page holds team tools a viewer does not see there. */
  viewerSubtitle?: string;
}

export interface RecentPageItem {
  id: string;
  label: string;
  href: string;
}

export interface HomeRecentEntry {
  id: string;
  kind: "page" | "product" | "store";
  section: string;
  title: string;
  href?: string;
  productId?: string;
}

export type HomeSearchPrefix = "sku" | "store" | "brand" | "status" | "go";

export interface HomeSearchTip {
  prefix: HomeSearchPrefix;
  syntax: string;
  description: string;
}

export const HOME_SEARCH_TIPS: HomeSearchTip[] = [
  { prefix: "sku", syntax: "sku:", description: "Search SKUs by name or model alias" },
  { prefix: "store", syntax: "store:", description: "Search monitored stores & cameras" },
  { prefix: "brand", syntax: "brand:", description: "Filter products by brand (Vinamilk, TH, Slide)" },
  { prefix: "status", syntax: "status:", description: "Filter by flagged, validated, or out-of-stock" },
  { prefix: "go", syntax: "go:", description: "Jump directly to Dashboard, Category, Model, Settings" },
];

// SKU codes and the flagged/validated filter are the team's (Category shows them to field_team and team_admin only).
const VIEWER_SEARCH_TIPS: HomeSearchTip[] = HOME_SEARCH_TIPS.map((tip) =>
  tip.prefix === "sku"
    ? { ...tip, description: "Search SKUs by name" }
    : tip.prefix === "status"
      ? { ...tip, description: "Filter by out-of-stock" }
      : tip
);

/** The search tips for a team account (field_team/team_admin) or a viewer; the same list on every call. */
export function homeSearchTips(isTeam: boolean): HomeSearchTip[] {
  return isTeam ? HOME_SEARCH_TIPS : VIEWER_SEARCH_TIPS;
}

/** Pages offered by the search box. */
export const HOME_SEARCH_PAGES: HomeSearchPageItem[] = [
  {
    id: "page-dashboard",
    section: "Dashboard",
    title: "Overview",
    subtitle: "KPIs, stock count, OSA & shelf events",
    href: "/dashboard",
  },
  {
    id: "page-category",
    section: "Category",
    title: "Products SKU List",
    subtitle: "Browse all monitored SKUs, frames & review queue",
    viewerSubtitle: "Browse all monitored SKUs & frames",
    href: "/category",
  },
  {
    id: "page-model",
    section: "Model",
    title: "Quality & Audits",
    subtitle: "12 Datagent KPIs, frame labeller & live health",
    href: "/model",
    requiresTeamRole: true,
  },
  {
    id: "page-label",
    section: "Label",
    title: "Label studio",
    subtitle: "Today's work: shelf frames to label",
    href: "/label",
    requiresTeamRole: true,
  },
  {
    id: "page-settings",
    section: "Settings",
    title: "Workspace & Shelf Plan",
    subtitle: "Account, stores, opening hours & expected SKUs",
    href: "/settings",
  },
];

/** Default recents shown before the user clicks anything on Home. */
export const DEFAULT_HOME_RECENTS: HomeRecentEntry[] = [
  { id: "page-dashboard", kind: "page", section: "Dashboard", title: "Overview", href: "/dashboard" },
  { id: "page-category", kind: "page", section: "Category", title: "Products SKU List", href: "/category" },
  { id: "page-settings", kind: "page", section: "Settings", title: "Shelf Plan", href: "/settings" },
];

/** Backwards-compatible shortcut list. */
export const DEFAULT_RECENT_PAGES: RecentPageItem[] = [
  { id: "rec-dashboard", label: "Dashboard", href: "/dashboard" },
  { id: "rec-category", label: "Category", href: "/category" },
  { id: "rec-home", label: "Home", href: "/home" },
  { id: "rec-settings", label: "Settings", href: "/settings" },
];

const VALID_PREFIXES = new Set<HomeSearchPrefix>(["sku", "store", "brand", "status", "go"]);

/** Splits an optional prefix like "sku:vinamilk" or "status:flagged" out of the search query. */
export function parseHomeSearch(raw: string): { prefix: HomeSearchPrefix | null; term: string } {
  const trimmed = raw.trim();
  const colon = trimmed.indexOf(":");
  if (colon > 0) {
    const candidate = trimmed.slice(0, colon).toLowerCase() as HomeSearchPrefix;
    if (VALID_PREFIXES.has(candidate)) {
      return { prefix: candidate, term: trimmed.slice(colon + 1).trim().toLowerCase() };
    }
  }
  return { prefix: null, term: trimmed.toLowerCase() };
}

export interface HomeSearchMatches {
  products: HomeSearchProduct[];
  stores: ApiStore[];
  pages: HomeSearchPageItem[];
  total: number;
}

/** Filters products, stores and pages for the Home Ctrl+K search box, honoring prefix tips and user role.
 * canAccessModel: a team account (field_team/team_admin). Only the team gets the Model and Label pages, SKU codes
 * and the flagged/validated filter, as on Category. */
export function filterHomeSearch(
  rawQuery: string,
  products: HomeSearchProduct[],
  stores: ApiStore[],
  canAccessModel: boolean
): HomeSearchMatches {
  const { prefix, term } = parseHomeSearch(rawQuery);
  const allowedPages = HOME_SEARCH_PAGES.filter((p) => !p.requiresTeamRole || canAccessModel).map((p) =>
    !canAccessModel && p.viewerSubtitle ? { ...p, subtitle: p.viewerSubtitle } : p
  );

  const matchProduct = (p: HomeSearchProduct): boolean => {
    if (prefix === "brand") {
      return !term || `${p.brand} ${p.manufacturer}`.toLowerCase().includes(term);
    }
    if (prefix === "status") {
      if (!term) return true;
      if (canAccessModel) {
        if ("flagged".startsWith(term) || term === "flag" || term === "review") return p.isFlagged;
        if ("validated".startsWith(term) || term === "ok") return !p.isFlagged;
      }
      // the backend says what is out of stock: not a product off the shelf plan, nor one whose place is not in view
      if (term === "oos" || "out-of-stock".includes(term) || term === "empty") return p.stockStatus === "OOS";
      return false;
    }
    if (!term) return true;
    const text = canAccessModel
      ? `${p.name} ${p.sku} ${p.brand} ${p.manufacturer} ${p.category}`
      : `${p.name} ${p.brand} ${p.manufacturer} ${p.category}`;
    return text.toLowerCase().includes(term);
  };

  const matchStore = (s: ApiStore): boolean => {
    if (!term) return true;
    return `${s.store_id} ${s.store_name} ${s.camera_id ?? ""} ${s.district ?? ""}`.toLowerCase().includes(term);
  };

  const matchPage = (pg: HomeSearchPageItem): boolean => {
    if (!term) return true;
    return `${pg.section} ${pg.title} ${pg.subtitle} ${pg.href}`.toLowerCase().includes(term);
  };

  const matchedProducts =
    prefix === "store" || prefix === "go" ? [] : products.filter(matchProduct);
  const matchedStores =
    prefix === "sku" || prefix === "brand" || prefix === "status" || prefix === "go"
      ? []
      : stores.filter(matchStore);
  const matchedPages =
    prefix === "sku" || prefix === "brand" || prefix === "status" || prefix === "store"
      ? []
      : allowedPages.filter(matchPage);

  return {
    products: matchedProducts.slice(0, 5),
    stores: matchedStores.slice(0, 3),
    pages: matchedPages.slice(0, HOME_SEARCH_PAGES.length),
    total: matchedProducts.length + matchedStores.length + matchedPages.length,
  };
}

/** Inserts an entry at the front of the recent list, deduplicating by id and capping length. */
export function upsertRecentEntry(
  list: HomeRecentEntry[],
  entry: HomeRecentEntry,
  max = 5
): HomeRecentEntry[] {
  return [entry, ...list.filter((item) => item.id !== entry.id)].slice(0, max);
}

// The team's pages, and the review queue and flags that Category shows to field_team and team_admin only.
const TEAM_ONLY_RECENT_HREFS = new Set(["/model", "/label"]);
const TEAM_ONLY_RECENT_IDS = new Set(["attn-review", "attn-flagged"]);

/** The recents Home shows (at most max). Recents are kept per browser, not per account, so a viewer's list leaves
 * out the team's entries a team account may have left there. */
export function visibleRecents(list: HomeRecentEntry[], isTeam: boolean, max = 5): HomeRecentEntry[] {
  return list
    .filter(
      (r) => isTeam || !(TEAM_ONLY_RECENT_IDS.has(r.id) || (r.href !== undefined && TEAM_ONLY_RECENT_HREFS.has(r.href)))
    )
    .slice(0, max);
}

/** Sorts stores with pinned ids first, preserving alphabetical order inside each group. */
export function sortStoresWithPins(stores: ApiStore[], pinnedIds: Set<string>): ApiStore[] {
  return [...stores].sort((a, b) => {
    const aPinned = pinnedIds.has(a.store_id) ? 0 : 1;
    const bPinned = pinnedIds.has(b.store_id) ? 0 : 1;
    if (aPinned !== bPinned) return aPinned - bPinned;
    return a.store_id.localeCompare(b.store_id);
  });
}

export interface HomeStatusPill {
  tone: "warning" | "attention" | "live" | "neutral";
  text: string;
  href: string;
}

/** Chooses the single top status pill on Home: waiting for approval > products not loaded > display warning >
 * pending team work > live healthy. */
export function buildHomeStatusPill(params: {
  isApproved: boolean;
  canLabel: boolean;
  skuCount: number;
  displays: ApiDisplayStatus[];
  pendingReviewCount: number;
  pendingAuditCount: number;
  /** The first read of the product list did not come back. */
  productsFailed?: boolean;
}): HomeStatusPill {
  // Signed out, the page frame sends everyone to the login page: not approved here means signed in and waiting for
  // an administrator. Settings shows the account.
  if (!params.isApproved) {
    return {
      tone: "neutral",
      text: WAITING_TEXT,
      href: "/settings",
    };
  }
  if (params.productsFailed) {
    return {
      tone: "warning",
      text: "Products could not be loaded. Reload the page to try again.",
      href: "/dashboard",
    };
  }
  const hidden = params.displays.filter((d) => !d.visible);
  if (hidden.length > 0) {
    const cams = hidden.map((d) => d.camera_id).join(", ");
    return {
      tone: "warning",
      text: `${cams} cannot see the display — showing last measured counts`,
      href: "/dashboard",
    };
  }
  if (params.canLabel && (params.pendingReviewCount > 0 || params.pendingAuditCount > 0)) {
    const parts: string[] = [];
    if (params.pendingReviewCount > 0) {
      parts.push(`${params.pendingReviewCount} flagged in Review Queue`);
    }
    if (params.pendingAuditCount > 0) {
      parts.push(`${params.pendingAuditCount} frames pending audit`);
    }
    return {
      tone: "attention",
      text: parts.join(" · "),
      href: params.pendingReviewCount > 0 ? "/category" : "/label", // frames are labelled on the Label page
    };
  }
  return {
    tone: "live",
    text: `Live · ap-southeast-1 · ${params.skuCount} SKUs synced (UTC+7)`,
    href: "/dashboard",
  };
}

export type HomeAnalyticsMetric = Exclude<TrendMetric, "accuracy">;

export interface HomeAnalyticsTimeframe {
  days: number;
  label: string;
}

export const HOME_ANALYTICS_TIMEFRAMES: HomeAnalyticsTimeframe[] = [
  { days: 1, label: "Last 24 hours" },
  { days: 7, label: "Last 7 days" },
  { days: 14, label: "Last 14 days" },
];

export const DEFAULT_HOME_METRICS: [HomeAnalyticsMetric, HomeAnalyticsMetric] = ["total_stock", "osa"];

export interface HomeMetricMeta {
  key: HomeAnalyticsMetric;
  title: string;
  unit?: string;
  color: string;
}

export const HOME_ANALYTICS_METRICS: Record<HomeAnalyticsMetric, HomeMetricMeta> = {
  total_stock: {
    key: "total_stock",
    title: "Total On-Shelf Units",
    color: "#3B82F6",
  },
  osa: {
    key: "osa",
    title: "On-Shelf Availability (OSA)",
    unit: "%",
    color: "var(--cta-bg)",
  },
  oos: {
    key: "oos",
    title: "Out-of-Stock Events",
    color: "var(--danger-text)",
  },
  restock_volume: {
    key: "restock_volume",
    title: "Restock Volume",
    color: "var(--success-text)",
  },
};

export interface HomeMetricHeadline {
  valueText: string;
  deltaText: string | null;
  deltaTone: "up" | "down" | "neutral";
  subtitle: string | null;
}

/** Derives the big headline number and delta badge for each mini Analytics card on Home. */
export function homeMetricHeadline(
  metric: HomeAnalyticsMetric,
  kpi: ApiKpiResponse | null,
  points: { value: number | null }[] | null
): HomeMetricHeadline {
  if (!kpi) {
    return { valueText: "—", deltaText: null, deltaTone: "neutral", subtitle: null };
  }

  if (metric === "total_stock") {
    const val = kpi.total_on_shelf_units;
    return {
      valueText: Number.isFinite(val) ? val.toLocaleString("en-US") : "—",
      deltaText: kpi.active_stores_monitored > 0 ? `${kpi.active_stores_monitored}/${kpi.total_stores} stores` : null,
      deltaTone: "neutral",
      subtitle: "Current units on shelf across monitored stores",
    };
  }

  if (metric === "osa") {
    const cur = kpi.osa?.value ?? null;
    const prev = kpi.osa?.previous ?? null;
    if (cur === null) {
      return { valueText: "—", deltaText: null, deltaTone: "neutral", subtitle: null };
    }
    const pctText = `${(cur * 100).toFixed(1)}%`;
    let deltaText: string | null = null;
    let deltaTone: "up" | "down" | "neutral" = "neutral";
    if (prev !== null) {
      const diffPts = (cur - prev) * 100;
      deltaText = `${diffPts >= 0 ? "+" : "−"}${Math.abs(diffPts).toFixed(1)} pts`;
      deltaTone = diffPts > 0.05 ? "up" : diffPts < -0.05 ? "down" : "neutral";
    }
    return { valueText: pctText, deltaText, deltaTone, subtitle: "Share of checks with expected SKUs in stock" };
  }

  if (metric === "oos") {
    const sum = (points ?? []).reduce((acc, p) => acc + (typeof p.value === "number" ? p.value : 0), 0);
    const hasAny = (points ?? []).some((p) => typeof p.value === "number");
    const nowOos = kpi.oos_now?.count;
    return {
      valueText: hasAny ? sum.toLocaleString("en-US") : "—",
      deltaText: typeof nowOos === "number" ? `${nowOos} OOS now` : null,
      deltaTone: typeof nowOos === "number" && nowOos > 0 ? "down" : "neutral",
      subtitle: "Out-of-stock events started in period",
    };
  }

  // restock_volume
  const sum = (points ?? []).reduce((acc, p) => acc + (typeof p.value === "number" ? p.value : 0), 0);
  const hasAny = (points ?? []).some((p) => typeof p.value === "number");
  const change = kpi.restock_rate?.change_pct ?? null;
  const deltaText =
    change !== null ? `${change >= 0 ? "+" : "−"}${Math.abs(change).toFixed(1)}%` : null;
  const deltaTone: "up" | "down" | "neutral" =
    change === null ? "neutral" : change > 0 ? "up" : change < 0 ? "down" : "neutral";
  return {
    valueText: hasAny ? sum.toLocaleString("en-US") : "—",
    deltaText,
    deltaTone,
    subtitle: "Total units restocked in period",
  };
}
