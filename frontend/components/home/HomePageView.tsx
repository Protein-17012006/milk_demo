"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Box,
  ChevronRight,
  Cloud,
  Flag,
  Gauge,
  History,
  List,
  MoreHorizontal,
  Radio,
  Search,
  Star,
  Store,
  Tag,
  X,
} from "lucide-react";
import {
  DEFAULT_HOME_METRICS,
  DEFAULT_HOME_RECENTS,
  buildHomeStatusPill,
  filterHomeSearch,
  homeSearchTips,
  sortStoresWithPins,
  upsertRecentEntry,
  visibleRecents,
  type HomeAnalyticsMetric,
  type HomeRecentEntry,
  type HomeSearchPageItem,
  type HomeSearchProduct,
  type HomeSearchTip,
} from "@/lib/home-ui";
import { useAuth } from "@/lib/auth";
import { categoryOf } from "@/lib/category-ui";
import {
  createApiClient,
  type ApiDisplayStatus,
  type ApiKpiResponse,
  type ApiStore,
  type ApiTrendPoint,
} from "@/lib/api";
import { LIVE_REFRESH_MS } from "@/lib/config";
import { Skeleton } from "@/components/ui/Skeleton";
import { HomeAnalyticsSection } from "./HomeAnalyticsSection";

const RECENTS_STORAGE_KEY = "milk_demo_home_recents_v1";
const PINS_STORAGE_KEY = "milk_demo_pinned_stores_v1";
const STORAGE_CHANGE_EVENT = "milk-demo-home-storage";

const DEFAULT_RECENTS_RAW = JSON.stringify(DEFAULT_HOME_RECENTS);

function subscribeHomeStorage(onStoreChange: () => void) {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener(STORAGE_CHANGE_EVENT, onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener(STORAGE_CHANGE_EVENT, onStoreChange);
  };
}

function readRawStorage(key: string, fallback: string): string {
  try {
    return window.localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

function writeRawStorage(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
    window.dispatchEvent(new Event(STORAGE_CHANGE_EVENT));
  } catch {
    // ignore storage errors
  }
}

function parseRecentsJson(raw: string): HomeRecentEntry[] {
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) return parsed as HomeRecentEntry[];
  } catch {
    // ignore malformed json
  }
  return DEFAULT_HOME_RECENTS;
}

function parsePinsJson(raw: string): string[] {
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) return parsed.map(String);
  } catch {
    // ignore malformed json
  }
  return [];
}

type SearchDropdownItem =
  | { kind: "recent"; data: HomeRecentEntry }
  | { kind: "tip"; data: HomeSearchTip }
  | { kind: "product"; data: HomeSearchProduct }
  | { kind: "store"; data: ApiStore }
  | { kind: "page"; data: HomeSearchPageItem };

interface AttentionItem {
  id: string;
  label: string;
  count: number | null;
  href: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  tone: "danger" | "warning" | "neutral";
}

export function HomePageView() {
  const router = useRouter();
  const { user, isLoading: authLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const canLabel = isApproved && hasGroup("team_admin", "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);

  // Search state
  const [query, setQuery] = useState("");
  const [suggestionsOpen, setSuggestionsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  // Persisted UI state (recents + pinned stores) via hydration-safe external store
  const recentsRaw = useSyncExternalStore(
    subscribeHomeStorage,
    () => readRawStorage(RECENTS_STORAGE_KEY, DEFAULT_RECENTS_RAW),
    () => DEFAULT_RECENTS_RAW
  );
  const pinsRaw = useSyncExternalStore(
    subscribeHomeStorage,
    () => readRawStorage(PINS_STORAGE_KEY, "[]"),
    () => "[]"
  );
  const recents = useMemo(() => parseRecentsJson(recentsRaw), [recentsRaw]);
  const pinnedStoreIds = useMemo(() => parsePinsJson(pinsRaw), [pinsRaw]);
  const [recentsMenuOpen, setRecentsMenuOpen] = useState(false);

  // Live API state
  const [liveProducts, setLiveProducts] = useState<HomeSearchProduct[]>([]);
  const [liveStores, setLiveStores] = useState<ApiStore[]>([]);
  const [liveDisplays, setLiveDisplays] = useState<ApiDisplayStatus[]>([]);
  const [livePendingReviewCount, setLivePendingReviewCount] = useState<number>(0);
  const [livePendingAuditCount, setLivePendingAuditCount] = useState<number>(0);
  // The first read of the products or the stores did not come back (a failed 15 s refresh keeps what is on show).
  const [productsFailed, setProductsFailed] = useState(false);
  const [storesFailed, setStoresFailed] = useState(false);
  const [loadedCoreFor, setLoadedCoreFor] = useState<string>("");
  const coreKey = isApproved ? `${user?.sub ?? "auth"}|${canLabel ? 1 : 0}` : "";
  const [selectedProduct, setSelectedProduct] =
    useState<HomeSearchProduct | null>(null);

  // Analytics state
  const [analyticsDays, setAnalyticsDays] = useState<number>(1);
  const [analyticsMetrics, setAnalyticsMetrics] =
    useState<[HomeAnalyticsMetric, HomeAnalyticsMetric]>(DEFAULT_HOME_METRICS);
  const [liveKpi, setLiveKpi] = useState<ApiKpiResponse | null>(null);
  const [liveTrends, setLiveTrends] = useState<
    Partial<Record<HomeAnalyticsMetric, ApiTrendPoint[] | null>>
  >({});
  const [analyticsTick, setAnalyticsTick] = useState(0);
  const analyticsRequestKey = `${analyticsDays}|${analyticsMetrics.join(",")}|${analyticsTick}`;
  const [loadedAnalyticsKey, setLoadedAnalyticsKey] = useState<string>("");

  const searchContainerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const recentsMenuRef = useRef<HTMLDivElement>(null);

  const recordRecent = useCallback((entry: HomeRecentEntry) => {
    const current = parseRecentsJson(
      readRawStorage(RECENTS_STORAGE_KEY, DEFAULT_RECENTS_RAW)
    );
    const next = upsertRecentEntry(current, entry, 5);
    writeRawStorage(RECENTS_STORAGE_KEY, JSON.stringify(next));
  }, []);

  const clearRecents = () => {
    setRecentsMenuOpen(false);
    writeRawStorage(RECENTS_STORAGE_KEY, "[]");
  };

  const togglePinStore = (storeId: string) => {
    const current = parsePinsJson(readRawStorage(PINS_STORAGE_KEY, "[]"));
    const next = current.includes(storeId)
      ? current.filter((id) => id !== storeId)
      : [storeId, ...current];
    writeRawStorage(PINS_STORAGE_KEY, JSON.stringify(next));
  };

  // Load core Home operational data (products, stores, review queue, and pending audits for team roles)
  useEffect(() => {
    if (!isApproved) return;
    let cancelled = false;
    // background = the 15 s refresh: a failed one keeps what is on show; a failed first read says so (as on Category)
    const loadCore = (background: boolean) => {
      Promise.allSettled([
        api.getProducts(),
        api.getStores(),
        // the review queue is the team's tool (Category shows it to field_team and team_admin only)
        canLabel ? api.getReviewQueue("Chờ duyệt") : Promise.resolve(null),
        canLabel ? api.listAudits("pending", 0) : Promise.resolve(null),
      ]).then(([prodRes, storeRes, queueRes, auditRes]) => {
        if (cancelled) return;
        if (prodRes.status === "fulfilled") {
          setLiveProducts(
            prodRes.value.items.map((p) => ({
              id: p.sku_id,
              name: p.sku_name,
              sku: p.model_alias || p.sku_id,
              manufacturer: p.manufacturer || p.brand || "Unassigned",
              brand: p.brand || "",
              category: categoryOf(p.category),
              packType: (p.pack_type || "").toLowerCase().includes("bottle")
                ? "bottle"
                : "box",
              units: p.unit_count,
              // not in view: unit_count is the last reading there, not today's stock
              notInView: p.stock_status === "NOT_IN_VIEW",
              stockStatus: p.stock_status ?? null,
              confidence: p.confidence_score ?? 0,
              isFlagged: p.is_flagged ?? false,
              storesActive: p.stores_available,
              storesTotal: p.stores_total,
            }))
          );
          setLiveDisplays(prodRes.value.displays ?? []);
          setProductsFailed(false);
        } else if (!background) {
          setProductsFailed(true);
        }
        if (storeRes.status === "fulfilled") {
          setLiveStores(storeRes.value.items);
          setStoresFailed(false);
        } else if (!background) {
          setStoresFailed(true);
        }
        if (queueRes.status === "fulfilled" && queueRes.value) {
          setLivePendingReviewCount(queueRes.value.total);
        }
        if (auditRes.status === "fulfilled" && auditRes.value) {
          setLivePendingAuditCount(auditRes.value.items.length);
        }
        setLoadedCoreFor(coreKey);
      });
    };
    loadCore(false);
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") loadCore(true);
    }, LIVE_REFRESH_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [isApproved, canLabel, api, coreKey]);

  // Load Analytics block (KPI + the 2 selected trend series; keeps concurrency low)
  useEffect(() => {
    if (!isApproved) return;
    let cancelled = false;
    const uniqueMetrics = Array.from(new Set(analyticsMetrics));
    Promise.allSettled([
      api.getKpi({ days: analyticsDays }),
      ...uniqueMetrics.map((m) => api.getTrends(m, { days: analyticsDays })),
    ]).then(([kpiRes, ...trendResults]) => {
      if (cancelled) return;
      setLiveKpi(kpiRes.status === "fulfilled" ? kpiRes.value : null);
      const nextTrends: Partial<
        Record<HomeAnalyticsMetric, ApiTrendPoint[] | null>
      > = {};
      uniqueMetrics.forEach((m, idx) => {
        const res = trendResults[idx];
        nextTrends[m] =
          res && res.status === "fulfilled" ? res.value.points : null;
      });
      setLiveTrends(nextTrends);
      setLoadedAnalyticsKey(analyticsRequestKey);
    });
    return () => {
      cancelled = true;
    };
  }, [isApproved, api, analyticsDays, analyticsMetrics, analyticsRequestKey]);

  // Signed out, nothing from the API is shown.
  const products = useMemo(() => (isApproved ? liveProducts : []), [isApproved, liveProducts]);
  const stores = useMemo(() => (isApproved ? liveStores : []), [isApproved, liveStores]);
  const displays = useMemo(() => (isApproved ? liveDisplays : []), [isApproved, liveDisplays]);
  const pendingReviewCount = isApproved && canLabel ? livePendingReviewCount : 0;
  const pendingAuditCount = isApproved && canLabel ? livePendingAuditCount : 0;
  const kpi = isApproved ? liveKpi : null;
  const trends = useMemo(() => (isApproved ? liveTrends : {}), [isApproved, liveTrends]);
  const coreLoading = authLoading || (isApproved && loadedCoreFor !== coreKey);
  const analyticsLoading = authLoading || (isApproved && loadedAnalyticsKey !== analyticsRequestKey);

  // Derived lists
  const pinnedSet = useMemo(() => new Set(pinnedStoreIds), [pinnedStoreIds]);
  const sortedStores = useMemo(
    () => sortStoresWithPins(stores, pinnedSet),
    [stores, pinnedSet]
  );

  const displayByStore = useMemo(() => {
    const map = new Map<string, ApiDisplayStatus[]>();
    for (const d of displays) {
      const list = map.get(d.store_id) ?? [];
      list.push(d);
      map.set(d.store_id, list);
    }
    return map;
  }, [displays]);

  const flaggedSkuCount = useMemo(
    () => products.filter((p) => p.isFlagged).length,
    [products]
  );

  const attentionItems = useMemo<AttentionItem[]>(() => {
    const oosCount =
      typeof kpi?.oos_now?.count === "number" ? kpi.oos_now.count : null;
    const items: AttentionItem[] = [
      {
        id: "attn-review",
        label: "Review Queue",
        count: isApproved ? pendingReviewCount : null,
        href: "/category",
        icon: Flag,
        tone: pendingReviewCount > 0 ? "warning" : "neutral",
      },
      {
        id: "attn-oos",
        label: "Out of Stock Now",
        count: isApproved ? oosCount : null,
        href: "/dashboard",
        icon: AlertTriangle,
        tone: oosCount !== null && oosCount > 0 ? "danger" : "neutral",
      },
      {
        id: "attn-flagged",
        label: "Flagged SKUs",
        count: isApproved ? flaggedSkuCount : null,
        href: "/category",
        icon: Box,
        tone: flaggedSkuCount > 0 ? "warning" : "neutral",
      },
    ];
    if (canLabel) {
      items.push({
        id: "attn-audits",
        label: "Model Audits",
        count: pendingAuditCount,
        href: "/label", // frames are labelled on the Label page
        icon: Gauge,
        tone: pendingAuditCount > 0 ? "warning" : "neutral",
      });
    }
    // The review queue and the flags are the team's: Category shows them to field_team and team_admin only.
    return canLabel ? items : items.filter((item) => item.id === "attn-oos");
  }, [
    isApproved,
    canLabel,
    pendingReviewCount,
    pendingAuditCount,
    flaggedSkuCount,
    kpi,
  ]);

  const statusPill = useMemo(
    () =>
      buildHomeStatusPill({
        isApproved,
        canLabel,
        skuCount: products.length,
        displays,
        pendingReviewCount,
        pendingAuditCount,
        productsFailed,
      }),
    [
      isApproved,
      canLabel,
      products.length,
      displays,
      pendingReviewCount,
      pendingAuditCount,
      productsFailed,
    ]
  );

  // Search results (empty query shows Recents + Search tips like Cloudflare Screenshot 2)
  const isQueryEmpty = query.trim().length === 0;
  const searchMatches = useMemo(
    () =>
      isQueryEmpty
        ? { products: [], stores: [], pages: [], total: 0 }
        : filterHomeSearch(query, products, stores, canLabel),
    [isQueryEmpty, query, products, stores, canLabel]
  );

  const visibleRecentsInDropdown = useMemo(
    () => visibleRecents(recents, canLabel),
    [recents, canLabel]
  );
  // SKU codes and the flagged/validated filter are offered to the team only, as on Category
  const searchTips = homeSearchTips(canLabel);

  const flatDropdownItems = useMemo<SearchDropdownItem[]>(() => {
    if (isQueryEmpty) {
      return [
        ...visibleRecentsInDropdown.map((data) => ({
          kind: "recent" as const,
          data,
        })),
        ...searchTips.map((data) => ({ kind: "tip" as const, data })),
      ];
    }
    return [
      ...searchMatches.products.map((data) => ({
        kind: "product" as const,
        data,
      })),
      ...searchMatches.stores.map((data) => ({ kind: "store" as const, data })),
      ...searchMatches.pages.map((data) => ({ kind: "page" as const, data })),
    ];
  }, [isQueryEmpty, visibleRecentsInDropdown, searchTips, searchMatches]);

  const clampedActiveIndex =
    flatDropdownItems.length === 0
      ? -1
      : Math.min(activeIndex, flatDropdownItems.length - 1);

  // Global Ctrl+K / Cmd+K shortcut
  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
        setSuggestionsOpen(true);
        setActiveIndex(0);
      }
    };
    window.addEventListener("keydown", handleGlobalKeyDown);
    return () => window.removeEventListener("keydown", handleGlobalKeyDown);
  }, []);

  // Outside-click dismissal for Search popover & Recents menu
  useEffect(() => {
    if (!suggestionsOpen && !recentsMenuOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (
        searchContainerRef.current &&
        !searchContainerRef.current.contains(e.target as Node)
      ) {
        setSuggestionsOpen(false);
      }
      if (
        recentsMenuRef.current &&
        !recentsMenuRef.current.contains(e.target as Node)
      ) {
        setRecentsMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [suggestionsOpen, recentsMenuOpen]);

  const openProductPreview = useCallback(
    (product: HomeSearchProduct) => {
      setSelectedProduct(product);
      recordRecent({
        id: `sku:${product.id}`,
        kind: "product",
        section: "Category",
        title: product.name,
        productId: product.id,
      });
    },
    [recordRecent]
  );

  const navigateWithRecent = useCallback(
    (entry: HomeRecentEntry, href: string) => {
      recordRecent(entry);
      router.push(href);
    },
    [recordRecent, router]
  );

  const handleSelectDropdownItem = (item: SearchDropdownItem) => {
    if (item.kind === "tip") {
      setQuery(item.data.syntax);
      setActiveIndex(0);
      inputRef.current?.focus();
      return;
    }
    setSuggestionsOpen(false);
    if (item.kind === "page") {
      navigateWithRecent(
        {
          id: item.data.id,
          kind: "page",
          section: item.data.section,
          title: item.data.title,
          href: item.data.href,
        },
        item.data.href
      );
      return;
    }
    if (item.kind === "store") {
      navigateWithRecent(
        {
          id: `store:${item.data.store_id}`,
          kind: "store",
          section: "Stores",
          title: item.data.store_id,
          href: "/dashboard",
        },
        "/dashboard"
      );
      return;
    }
    if (item.kind === "product") {
      openProductPreview(item.data);
      return;
    }
    // kind === "recent"
    if (item.data.kind === "product" && item.data.productId) {
      const found = products.find((p) => p.id === item.data.productId);
      if (found) {
        openProductPreview(found);
        return;
      }
      router.push("/category");
      return;
    }
    if (item.data.href) {
      navigateWithRecent(item.data, item.data.href);
    }
  };

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      setSuggestionsOpen(false);
      inputRef.current?.blur();
      return;
    }
    if (!suggestionsOpen) {
      if (e.key === "ArrowDown" || e.key === "Enter") {
        setSuggestionsOpen(true);
      }
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (flatDropdownItems.length > 0) {
        setActiveIndex((prev) => (prev + 1) % flatDropdownItems.length);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (flatDropdownItems.length > 0) {
        setActiveIndex(
          (prev) =>
            (prev - 1 + flatDropdownItems.length) % flatDropdownItems.length
        );
      }
    } else if (e.key === "Enter" && clampedActiveIndex >= 0) {
      e.preventDefault();
      handleSelectDropdownItem(flatDropdownItems[clampedActiveIndex]);
    }
  };

  const handleMetricChange = (slot: 0 | 1, next: HomeAnalyticsMetric) => {
    setAnalyticsMetrics((prev) => {
      const copy: [HomeAnalyticsMetric, HomeAnalyticsMetric] = [
        prev[0],
        prev[1],
      ];
      copy[slot] = next;
      return copy;
    });
  };

  const displayName = user?.email ? user.email.split("@")[0] : null;

  return (
    <div className="flex min-h-full w-full flex-col items-center bg-[var(--canvas-bg)] px-5 pt-10 pb-14 md:px-8 lg:pt-14">
      {/* Top Status Pill */}
      {coreLoading ? (
        <Skeleton className="h-[32px] w-[280px] rounded-full" />
      ) : (
        <Link
          href={statusPill.href}
          className={`inline-flex max-w-full items-center gap-2 rounded-full border px-3.5 py-1.5 text-[12px] font-medium transition-colors ${
            statusPill.tone === "warning" || statusPill.tone === "attention"
              ? "border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)] hover:border-[var(--cta-bg)]/40"
              : "border-[var(--border-subtle)] bg-[var(--surface-pill)] text-[var(--text-secondary)] hover:bg-[var(--surface-pill-hover)] hover:text-[var(--text-primary)]"
          }`}
        >
          {statusPill.tone === "warning" ? (
            <AlertTriangle
              className="h-3.5 w-3.5 shrink-0 text-[var(--cta-bg)]"
              strokeWidth={2}
            />
          ) : statusPill.tone === "attention" ? (
            <Flag
              className="h-3.5 w-3.5 shrink-0 text-[var(--cta-bg)]"
              strokeWidth={2}
            />
          ) : statusPill.tone === "live" ? (
            <Radio
              className="h-3.5 w-3.5 shrink-0 text-[var(--success-text)]"
              strokeWidth={2}
            />
          ) : (
            <Cloud
              className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
              strokeWidth={2}
            />
          )}
          <span className="truncate">{statusPill.text}</span>
          <ChevronRight className="h-3.5 w-3.5 shrink-0 opacity-60" />
        </Link>
      )}

      {/* Hero Heading */}
      <h1 className="mt-5 text-center text-[24px] font-medium tracking-[-0.02em] text-[var(--text-primary)] sm:text-[28px]">
        {displayName ? `Ready when you are, ${displayName}.` : "Ready when you are."}
      </h1>

      {/* Centered Search Bar + Popover */}
      <div
        ref={searchContainerRef}
        className="relative mt-6 w-full max-w-[780px]"
      >
        <div
          onClick={() => {
            inputRef.current?.focus();
            setSuggestionsOpen(true);
          }}
          className={`flex h-[46px] w-full items-center gap-2.5 rounded-xl border bg-[var(--surface-subtle)] px-3.5 transition-all ${
            suggestionsOpen
              ? "border-[var(--text-muted)] shadow-[0_2px_10px_rgba(0,0,0,0.06)]"
              : "border-[var(--border-strong)] hover:border-[var(--text-muted)]"
          }`}
        >
          <Search
            className="h-[16px] w-[16px] shrink-0 text-[var(--text-muted)]"
            strokeWidth={1.9}
          />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onFocus={() => {
              setSuggestionsOpen(true);
              setActiveIndex(0);
            }}
            onChange={(e) => {
              setQuery(e.target.value);
              setSuggestionsOpen(true);
              setActiveIndex(0);
            }}
            onKeyDown={handleInputKeyDown}
            placeholder="Search products, stores, or pages..."
            aria-label="Search products, stores, or pages"
            aria-expanded={suggestionsOpen}
            aria-controls="home-search-popover"
            role="combobox"
            aria-autocomplete="list"
            className="min-w-0 flex-1 bg-transparent text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none"
          />
          {query && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setQuery("");
                setActiveIndex(0);
                inputRef.current?.focus();
              }}
              aria-label="Clear search"
              className="rounded-full p-0.5 text-[var(--text-muted)] hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
          <div className="hidden shrink-0 items-center gap-1 sm:flex">
            <kbd className="rounded-md border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-1.5 py-0.5 font-sans text-[10.5px] font-medium text-[var(--text-muted)]">
              Ctrl
            </kbd>
            <kbd className="rounded-md border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-1.5 py-0.5 font-sans text-[10.5px] font-medium text-[var(--text-muted)]">
              K
            </kbd>
          </div>
        </div>

        {/* Search Popover (Recents + Search tips when empty; Matches when typing) */}
        {suggestionsOpen && (
          <div
            id="home-search-popover"
            role="listbox"
            className="absolute left-0 right-0 top-[54px] z-30 overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] shadow-[0_12px_32px_rgba(0,0,0,0.16)]"
          >
            <div className="max-h-[380px] overflow-y-auto p-2">
              {isQueryEmpty ? (
                <>
                  {visibleRecentsInDropdown.length > 0 && (
                    <div>
                      <div className="px-2.5 pt-1.5 pb-1 text-[11.5px] font-medium text-[var(--text-muted)]">
                        Recents
                      </div>
                      <div className="flex flex-col gap-0.5">
                        {visibleRecentsInDropdown.map((item, idx) => {
                          const isActive = clampedActiveIndex === idx;
                          return (
                            <button
                              key={item.id}
                              type="button"
                              role="option"
                              aria-selected={isActive}
                              onMouseEnter={() => setActiveIndex(idx)}
                              onClick={() =>
                                handleSelectDropdownItem({
                                  kind: "recent",
                                  data: item,
                                })
                              }
                              className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors cursor-pointer ${
                                isActive
                                  ? "bg-[var(--surface-pill)]"
                                  : "hover:bg-[var(--surface-subtle)]"
                              }`}
                            >
                              <span className="flex min-w-0 items-center gap-2.5">
                                {item.kind === "product" ? (
                                  <Box className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                                ) : item.kind === "store" ? (
                                  <Store className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                                ) : (
                                  <History className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                                )}
                                <span className="truncate font-medium text-[var(--text-primary)]">
                                  {item.title}
                                </span>
                                <span className="shrink-0 text-[var(--text-muted)]">—</span>
                                <span className="truncate text-[12.5px] text-[var(--text-secondary)]">
                                  {item.section}
                                </span>
                              </span>
                              {isActive && (
                                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Search Tips (prefix hints) */}
                  <div className={visibleRecentsInDropdown.length > 0 ? "mt-2" : ""}>
                    <div className="px-2.5 pt-1.5 pb-1 text-[11.5px] font-medium text-[var(--text-muted)]">
                      Search tips
                    </div>
                    <div className="flex flex-col gap-0.5">
                      {searchTips.map((tip, tIdx) => {
                        const flatIdx = visibleRecentsInDropdown.length + tIdx;
                        const isActive = clampedActiveIndex === flatIdx;
                        return (
                          <button
                            key={tip.prefix}
                            type="button"
                            role="option"
                            aria-selected={isActive}
                            onMouseEnter={() => setActiveIndex(flatIdx)}
                            onClick={() =>
                              handleSelectDropdownItem({
                                kind: "tip",
                                data: tip,
                              })
                            }
                            className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-[12.5px] transition-colors cursor-pointer ${
                              isActive
                                ? "bg-[var(--surface-pill)]"
                                : "hover:bg-[var(--surface-subtle)]"
                            }`}
                          >
                            <span className="flex min-w-0 items-center gap-2.5">
                              <Tag className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                              <span className="font-mono text-[12px] font-semibold text-[var(--text-primary)]">
                                {tip.syntax}
                              </span>
                              <span className="text-[var(--text-muted)]">—</span>
                              <span className="truncate text-[var(--text-secondary)]">
                                {tip.description}
                              </span>
                            </span>
                            {isActive && (
                              <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </>
              ) : flatDropdownItems.length === 0 ? (
                <div className="px-3 py-8 text-center text-[13px] text-[var(--text-muted)]">
                  No matching products, stores, or pages for &ldquo;{query}&rdquo;
                </div>
              ) : (
                <>
                  {searchMatches.products.length > 0 && (
                    <div>
                      <div className="px-2.5 pt-1.5 pb-1 text-[11.5px] font-medium text-[var(--text-muted)]">
                        Products
                      </div>
                      <div className="flex flex-col gap-0.5">
                        {searchMatches.products.map((product, idx) => {
                          const isActive = clampedActiveIndex === idx;
                          return (
                            <button
                              key={product.id}
                              type="button"
                              role="option"
                              aria-selected={isActive}
                              onMouseEnter={() => setActiveIndex(idx)}
                              onClick={() =>
                                handleSelectDropdownItem({
                                  kind: "product",
                                  data: product,
                                })
                              }
                              className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors cursor-pointer ${
                                isActive
                                  ? "bg-[var(--surface-pill)]"
                                  : "hover:bg-[var(--surface-subtle)]"
                              }`}
                            >
                              <div className="flex min-w-0 items-center gap-2.5">
                                <Box className="h-4 w-4 shrink-0 text-[var(--cta-bg)]" />
                                <div className="min-w-0">
                                  <p className="truncate text-[13px] font-medium text-[var(--text-primary)]">
                                    {product.name}
                                  </p>
                                  <p className="truncate text-[11.5px] text-[var(--text-secondary)]">
                                    {/* the SKU code and the flag are the team's, as on Category */}
                                    {canLabel ? `${product.sku} · ` : ""}
                                    {product.notInView ? "Not in view" : `${product.units} units`}
                                    {canLabel && product.isFlagged ? " · Flagged" : ""}
                                  </p>
                                </div>
                              </div>
                              {isActive && (
                                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {searchMatches.stores.length > 0 && (
                    <div className={searchMatches.products.length > 0 ? "mt-2" : ""}>
                      <div className="px-2.5 pt-1.5 pb-1 text-[11.5px] font-medium text-[var(--text-muted)]">
                        Stores
                      </div>
                      <div className="flex flex-col gap-0.5">
                        {searchMatches.stores.map((st, sIdx) => {
                          const flatIdx = searchMatches.products.length + sIdx;
                          const isActive = clampedActiveIndex === flatIdx;
                          return (
                            <button
                              key={st.store_id}
                              type="button"
                              role="option"
                              aria-selected={isActive}
                              onMouseEnter={() => setActiveIndex(flatIdx)}
                              onClick={() =>
                                handleSelectDropdownItem({
                                  kind: "store",
                                  data: st,
                                })
                              }
                              className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors cursor-pointer ${
                                isActive
                                  ? "bg-[var(--surface-pill)]"
                                  : "hover:bg-[var(--surface-subtle)]"
                              }`}
                            >
                              <span className="flex min-w-0 items-center gap-2.5">
                                <Store className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                                <span className="truncate font-medium text-[var(--text-primary)]">
                                  {st.store_id}
                                </span>
                                <span className="text-[var(--text-muted)]">—</span>
                                <span className="truncate text-[12px] text-[var(--text-secondary)]">
                                  {st.store_name}
                                  {st.camera_id ? ` · ${st.camera_id}` : ""}
                                </span>
                              </span>
                              {isActive && (
                                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {searchMatches.pages.length > 0 && (
                    <div
                      className={
                        searchMatches.products.length > 0 ||
                        searchMatches.stores.length > 0
                          ? "mt-2"
                          : ""
                      }
                    >
                      <div className="px-2.5 pt-1.5 pb-1 text-[11.5px] font-medium text-[var(--text-muted)]">
                        Pages
                      </div>
                      <div className="flex flex-col gap-0.5">
                        {searchMatches.pages.map((pg, pIdx) => {
                          const flatIdx =
                            searchMatches.products.length +
                            searchMatches.stores.length +
                            pIdx;
                          const isActive = clampedActiveIndex === flatIdx;
                          return (
                            <button
                              key={pg.id}
                              type="button"
                              role="option"
                              aria-selected={isActive}
                              onMouseEnter={() => setActiveIndex(flatIdx)}
                              onClick={() =>
                                handleSelectDropdownItem({
                                  kind: "page",
                                  data: pg,
                                })
                              }
                              className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors cursor-pointer ${
                                isActive
                                  ? "bg-[var(--surface-pill)]"
                                  : "hover:bg-[var(--surface-subtle)]"
                              }`}
                            >
                              <span className="flex min-w-0 items-center gap-2.5">
                                <List className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                                <span className="truncate font-medium text-[var(--text-primary)]">
                                  {pg.section} / {pg.title}
                                </span>
                                <span className="truncate text-[12px] text-[var(--text-secondary)]">
                                  — {pg.subtitle}
                                </span>
                              </span>
                              {isActive && (
                                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>

            {/* Popover Footer */}
            <div className="flex items-center justify-between border-t border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2 text-[11px] text-[var(--text-muted)]">
              <div className="flex items-center gap-3">
                <span className="inline-flex items-center gap-1">
                  <kbd className="rounded border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-1 py-0.5 font-sans text-[10px] text-[var(--text-secondary)]">
                    ↑
                  </kbd>
                  <kbd className="rounded border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-1 py-0.5 font-sans text-[10px] text-[var(--text-secondary)]">
                    ↓
                  </kbd>
                  <span>to navigate</span>
                </span>
                <span className="inline-flex items-center gap-1">
                  <kbd className="rounded border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-1 py-0.5 font-sans text-[10px] text-[var(--text-secondary)]">
                    ↵
                  </kbd>
                  <span>to select</span>
                </span>
              </div>
              {!isQueryEmpty && searchMatches.total > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setSuggestionsOpen(false);
                    router.push("/category");
                  }}
                  className="font-medium text-[var(--cta-soft-text)] hover:underline cursor-pointer"
                >
                  Browse all in Category ›
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* 3-Column Quick Access Grid (Stores | Needs Attention | Recents) */}
      <section
        aria-label="Quick access"
        className="mt-8 grid w-full max-w-[780px] grid-cols-1 gap-x-7 gap-y-7 md:grid-cols-3"
      >
        {/* Column 1: Stores > */}
        <div className="flex min-w-0 flex-col">
          <div className="flex items-center justify-between pb-2">
            <Link
              href="/settings"
              className="inline-flex items-center gap-1 text-[12px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
            >
              <span>Stores</span>
              <ChevronRight className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            </Link>
            <Link
              href="/settings"
              aria-label="Manage stores"
              className="rounded-full p-1 text-[var(--text-muted)] hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] transition-colors"
            >
              <MoreHorizontal className="h-3.5 w-3.5" />
            </Link>
          </div>

          <div className="divide-y divide-[var(--border-subtle)]">
            {coreLoading ? (
              Array.from({ length: 2 }).map((_, i) => (
                <div key={i} className="flex h-[42px] items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Skeleton className="h-3.5 w-3.5 rounded-[4px]" />
                    <Skeleton className="h-3.5 w-[92px]" />
                  </div>
                  <Skeleton className="h-3.5 w-3.5 rounded-[4px]" />
                </div>
              ))
            ) : !isApproved ? (
              <p className="py-3 text-[12px] text-[var(--text-muted)]">
                Stores appear once your account is approved.
              </p>
            ) : storesFailed ? (
              <p className="py-3 text-[12px] text-[var(--text-muted)]">
                Stores could not be loaded. Reload the page to try again.
              </p>
            ) : sortedStores.length === 0 ? (
              <p className="py-3 text-[12px] text-[var(--text-muted)]">
                No stores synced yet.
              </p>
            ) : (
              sortedStores.slice(0, 5).map((st) => {
                const pinned = pinnedSet.has(st.store_id);
                const storeDisplays = displayByStore.get(st.store_id) ?? [];
                const hasHiddenDisplay = storeDisplays.some((d) => !d.visible);
                const iconColor = hasHiddenDisplay
                  ? "text-[var(--cta-bg)]"
                  : st.has_recent_capture
                    ? "text-[var(--success-text)]"
                    : "text-[var(--text-muted)]";
                const statusTitle = hasHiddenDisplay
                  ? "Display not in view"
                  : st.has_recent_capture
                    ? "Live captures active"
                    : "No recent capture";

                return (
                  <div
                    key={st.store_id}
                    className="group flex h-[42px] items-center justify-between gap-2 transition-colors hover:bg-[var(--surface-subtle)] rounded-lg px-1.5 -mx-1.5"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        navigateWithRecent(
                          {
                            id: `store:${st.store_id}`,
                            kind: "store",
                            section: "Stores",
                            title: st.store_id,
                            href: "/dashboard",
                          },
                          "/dashboard"
                        )
                      }
                      className="flex min-w-0 flex-1 items-center gap-2 text-left cursor-pointer"
                    >
                      <span title={statusTitle} className="inline-flex shrink-0">
                        {hasHiddenDisplay ? (
                          <AlertTriangle
                            className={`h-3.5 w-3.5 ${iconColor}`}
                            strokeWidth={1.9}
                          />
                        ) : (
                          <Store
                            className={`h-3.5 w-3.5 ${iconColor}`}
                            strokeWidth={1.8}
                          />
                        )}
                      </span>
                      <span className="truncate text-[12.5px] font-medium text-[var(--text-primary)]">
                        {st.store_id}
                      </span>
                      {st.camera_id && (
                        <span className="hidden truncate text-[11px] text-[var(--text-muted)] xl:inline">
                          {st.camera_id}
                        </span>
                      )}
                    </button>
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => togglePinStore(st.store_id)}
                        aria-label={
                          pinned
                            ? `Unpin ${st.store_id}`
                            : `Pin ${st.store_id}`
                        }
                        className={`rounded-full p-1 transition-colors cursor-pointer ${
                          pinned
                            ? "text-[var(--cta-bg)]"
                            : "text-[var(--border-strong)] opacity-80 hover:text-[var(--text-muted)] group-hover:opacity-100"
                        }`}
                      >
                        <Star
                          className="h-3.5 w-3.5"
                          fill={pinned ? "currentColor" : "none"}
                        />
                      </button>
                      <ChevronRight className="h-3.5 w-3.5 text-[var(--text-muted)] transition-transform group-hover:translate-x-0.5 group-hover:text-[var(--text-primary)]" />
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Column 2: Needs Attention > (Option A) */}
        {/* The review queue is the team's (Category shows it to field_team and team_admin only); a viewer's one
            item, Out of Stock Now, goes to the Dashboard, and so does the header. */}
        <div className="flex min-w-0 flex-col">
          <div className="flex items-center justify-between pb-2">
            <Link
              href={canLabel ? "/category" : "/dashboard"}
              className="inline-flex items-center gap-1 text-[12px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
            >
              <span>Needs Attention</span>
              <ChevronRight className="h-3.5 w-3.5 text-[var(--text-muted)]" />
            </Link>
            <Link
              href={canLabel ? "/category" : "/dashboard"}
              aria-label={canLabel ? "Open review queue" : "Open Dashboard"}
              className="rounded-full p-1 text-[var(--text-muted)] hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] transition-colors"
            >
              <MoreHorizontal className="h-3.5 w-3.5" />
            </Link>
          </div>

          <div className="divide-y divide-[var(--border-subtle)]">
            {coreLoading ? (
              Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="flex h-[42px] items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Skeleton className="h-3.5 w-3.5 rounded-[4px]" />
                    <Skeleton className="h-3.5 w-[108px]" />
                  </div>
                  <Skeleton className="h-5 w-7 rounded-full" />
                </div>
              ))
            ) : (
              attentionItems.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() =>
                      navigateWithRecent(
                        {
                          id: item.id,
                          kind: "page",
                          section: "Attention",
                          title: item.label,
                          href: item.href,
                        },
                        item.href
                      )
                    }
                    className="group flex h-[42px] w-full items-center justify-between gap-2 rounded-lg px-1.5 -mx-1.5 text-left transition-colors hover:bg-[var(--surface-subtle)] cursor-pointer"
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <Icon
                        className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
                        strokeWidth={1.8}
                      />
                      <span className="truncate text-[12.5px] font-medium text-[var(--text-primary)]">
                        {item.label}
                      </span>
                    </span>
                    <span className="flex shrink-0 items-center gap-1.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                          item.count === null
                            ? "bg-[var(--surface-pill)] text-[var(--text-muted)]"
                            : item.tone === "danger"
                              ? "bg-[var(--danger-bg)] text-[var(--danger-text)]"
                              : item.tone === "warning"
                                ? "bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]"
                                : "bg-[var(--surface-pill)] text-[var(--text-secondary)]"
                        }`}
                      >
                        {item.count === null ? "—" : item.count}
                      </span>
                      <ChevronRight className="h-3.5 w-3.5 text-[var(--text-muted)] transition-transform group-hover:translate-x-0.5 group-hover:text-[var(--text-primary)]" />
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Column 3: Recents */}
        <div className="flex min-w-0 flex-col">
          <div className="flex items-center justify-between pb-2">
            <span className="text-[12px] font-medium text-[var(--text-secondary)]">
              Recents
            </span>
            <div ref={recentsMenuRef} className="relative">
              <button
                type="button"
                onClick={() => setRecentsMenuOpen((prev) => !prev)}
                aria-label="Recent items options"
                className="rounded-full p-1 text-[var(--text-muted)] hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
              >
                <MoreHorizontal className="h-3.5 w-3.5" />
              </button>
              {recentsMenuOpen && (
                <div className="absolute right-0 top-7 z-20 w-[140px] rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-1 shadow-[0_8px_24px_rgba(0,0,0,0.12)]">
                  <button
                    type="button"
                    onClick={clearRecents}
                    className="w-full rounded-lg px-2.5 py-1.5 text-left text-[12px] text-[var(--danger-text)] hover:bg-[var(--danger-bg)] transition-colors cursor-pointer"
                  >
                    Clear recents
                  </button>
                </div>
              )}
            </div>
          </div>

          <div className="divide-y divide-[var(--border-subtle)]">
            {visibleRecentsInDropdown.length === 0 ? (
              <p className="py-3 text-[12px] text-[var(--text-muted)]">
                Recently opened pages and SKUs appear here.
              </p>
            ) : (
              visibleRecentsInDropdown.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() =>
                    handleSelectDropdownItem({ kind: "recent", data: item })
                  }
                  className="group flex h-[42px] w-full items-center justify-between gap-2 rounded-lg px-1.5 -mx-1.5 text-left transition-colors hover:bg-[var(--surface-subtle)] cursor-pointer"
                >
                  <span className="flex min-w-0 items-center gap-2 text-[12.5px]">
                    <History
                      className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
                      strokeWidth={1.8}
                    />
                    <span className="truncate">
                      <span className="text-[var(--text-secondary)]">{item.section}</span>
                      <span className="mx-1 text-[var(--text-muted)]">/</span>
                      <span className="font-medium text-[var(--text-primary)]">
                        {item.title}
                      </span>
                    </span>
                  </span>
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] transition-transform group-hover:translate-x-0.5 group-hover:text-[var(--text-primary)]" />
                </button>
              ))
            )}
          </div>
        </div>
      </section>

      {/* Bottom Analytics Section (Total On-Shelf Units + On-Shelf Availability by default) */}
      <HomeAnalyticsSection
        isApproved={isApproved}
        days={analyticsDays}
        onDaysChange={setAnalyticsDays}
        metrics={analyticsMetrics}
        onMetricChange={handleMetricChange}
        kpi={kpi}
        trends={trends}
        loading={analyticsLoading}
        onRefresh={() => setAnalyticsTick((t) => t + 1)}
      />

      {/* Quick Product Preview Modal */}
      {selectedProduct && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 dark:bg-black/60 p-4 backdrop-blur-[1px]"
          onClick={() => setSelectedProduct(null)}
        >
          <div
            className="w-full max-w-[460px] rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-5 shadow-[0_16px_40px_rgba(0,0,0,0.2)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]">
                  <Box className="h-5 w-5" strokeWidth={1.8} />
                </span>
                <div>
                  <h3 className="text-[15px] font-medium text-[var(--text-primary)]">
                    {selectedProduct.name}
                  </h3>
                  <p className="text-[12px] text-[var(--text-secondary)]">
                    {canLabel ? `${selectedProduct.sku} · ` : ""}
                    {selectedProduct.manufacturer}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedProduct(null)}
                aria-label="Close product preview"
                className="flex h-7 w-7 items-center justify-center rounded-full text-[var(--text-muted)] hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* the model's confidence is the team's, as on Category */}
            <div className={`mt-4 grid gap-2.5 ${canLabel ? "grid-cols-3" : "grid-cols-2"}`}>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3">
                <p className="text-[11px] text-[var(--text-secondary)]">On-Shelf Units</p>
                <p className="mt-1 text-[16px] font-semibold tabular-nums text-[var(--text-primary)]">
                  {selectedProduct.notInView ? "Not in view" : selectedProduct.units}
                </p>
              </div>
              {canLabel && (
                <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3">
                  <p className="text-[11px] text-[var(--text-secondary)]">Confidence</p>
                  <p className="mt-1 text-[16px] font-semibold tabular-nums text-[var(--text-primary)]">
                    {selectedProduct.confidence.toFixed(2)}
                  </p>
                </div>
              )}
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-3">
                <p className="text-[11px] text-[var(--text-secondary)]">Store Presence</p>
                <p className="mt-1 text-[16px] font-semibold tabular-nums text-[var(--text-primary)]">
                  {selectedProduct.storesActive}/{selectedProduct.storesTotal}
                </p>
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSelectedProduct(null)}
                className="inline-flex h-9 items-center justify-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-4 text-[13px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  setSelectedProduct(null);
                  router.push("/category");
                }}
                className="inline-flex h-9 items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] disabled:opacity-50 cursor-pointer"
              >
                Open in Category
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
