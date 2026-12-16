import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  HOME_SEARCH_TIPS,
  buildHomeStatusPill,
  filterHomeSearch,
  homeMetricHeadline,
  homeSearchTips,
  parseHomeSearch,
  sortStoresWithPins,
  upsertRecentEntry,
  visibleRecents,
  type HomeRecentEntry,
  type HomeSearchProduct,
} from "./home-ui.ts";
import { WAITING_TEXT } from "./shell-ui.ts";
import type { ApiKpiResponse, ApiStore } from "./api-types.ts";

const PRODUCTS: HomeSearchProduct[] = [
  {
    id: "sku-vnm-1",
    name: "Vinamilk 100% Fresh Milk",
    sku: "TMP-MLK-VNM-01",
    manufacturer: "Vinamilk JSC",
    brand: "Vinamilk",
    category: "Milk",
    packType: "box",
    units: 12,
    stockStatus: "IN_STOCK",
    confidence: 0.92,
    isFlagged: false,
    storesActive: 1,
    storesTotal: 1,
  },
  {
    id: "sku-th-1",
    name: "TH true MILK 180ml",
    sku: "TMP-MLK-TH-00",
    manufacturer: "TH Group",
    brand: "TH true MILK",
    category: "Milk",
    packType: "box",
    units: 0,
    stockStatus: "OOS",
    confidence: 0.55,
    isFlagged: true,
    storesActive: 0,
    storesTotal: 1,
  },
];

const STORES: ApiStore[] = [
  {
    store_id: "DEMO-S02",
    store_name: "Demo Store S02",
    camera_id: "CAM-S02-A",
    last_capture_timestamp: null,
    has_recent_capture: false,
  },
  {
    store_id: "DEMO-S01",
    store_name: "Demo Store S01",
    camera_id: "CAM-S01-A",
    last_capture_timestamp: "2026-12-03T10:00:00+07:00",
    has_recent_capture: true,
  },
];

describe("parseHomeSearch", () => {
  it("parses supported prefixes and normalizes case", () => {
    assert.deepEqual(parseHomeSearch("SKU: Vinamilk"), { prefix: "sku", term: "vinamilk" });
    assert.deepEqual(parseHomeSearch("status:Flagged"), { prefix: "status", term: "flagged" });
    assert.deepEqual(parseHomeSearch("go: model"), { prefix: "go", term: "model" });
  });

  it("treats unknown prefix as plain query", () => {
    assert.deepEqual(parseHomeSearch("foo:bar"), { prefix: null, term: "foo:bar" });
  });
});

describe("filterHomeSearch", () => {
  it("filters by status:flagged and status:oos", () => {
    const flagged = filterHomeSearch("status:flagged", PRODUCTS, STORES, true);
    assert.deepEqual(
      flagged.products.map((p) => p.id),
      ["sku-th-1"]
    );
    assert.equal(flagged.stores.length, 0);
    assert.equal(flagged.pages.length, 0);

    const oos = filterHomeSearch("status:oos", PRODUCTS, STORES, true);
    assert.deepEqual(
      oos.products.map((p) => p.id),
      ["sku-th-1"]
    );
  });

  it("filters by store: and hides Model page for datagent role", () => {
    const storeRes = filterHomeSearch("store:S01", PRODUCTS, STORES, false);
    assert.deepEqual(
      storeRes.stores.map((s) => s.store_id),
      ["DEMO-S01"]
    );
    assert.equal(storeRes.products.length, 0);

    const goGuest = filterHomeSearch("go:", PRODUCTS, STORES, false);
    assert.equal(
      goGuest.pages.some((p) => p.href === "/model"),
      false
    );

    const goTeam = filterHomeSearch("go:", PRODUCTS, STORES, true);
    assert.equal(
      goTeam.pages.some((p) => p.href === "/model"),
      true
    );
  });
});

describe("upsertRecentEntry and sortStoresWithPins", () => {
  it("deduplicates by id and keeps most recent first capped to max", () => {
    const base = [
      { id: "a", kind: "page" as const, section: "A", title: "One" },
      { id: "b", kind: "page" as const, section: "B", title: "Two" },
    ];
    const updated = upsertRecentEntry(
      base,
      { id: "b", kind: "page", section: "B", title: "Two updated" },
      2
    );
    assert.deepEqual(
      updated.map((x) => x.id),
      ["b", "a"]
    );
    assert.equal(updated[0].title, "Two updated");
  });

  it("places pinned stores before unpinned stores", () => {
    const sorted = sortStoresWithPins(STORES, new Set(["DEMO-S02"]));
    assert.deepEqual(
      sorted.map((s) => s.store_id),
      ["DEMO-S02", "DEMO-S01"]
    );
  });
});

describe("buildHomeStatusPill", () => {
  it("prioritizes display warning over pending work and live pill", () => {
    const warn = buildHomeStatusPill({
      isApproved: true,
      canLabel: true,
      skuCount: 16,
      displays: [
        { camera_id: "CAM-S01-A", store_id: "DEMO-S01", visible: false, since: null, last_visible_at: null },
      ],
      pendingReviewCount: 3,
      pendingAuditCount: 2,
    });
    assert.equal(warn.tone, "warning");
    assert.match(warn.text, /CAM-S01-A/);

    const attn = buildHomeStatusPill({
      isApproved: true,
      canLabel: true,
      skuCount: 16,
      displays: [],
      pendingReviewCount: 3,
      pendingAuditCount: 2,
    });
    assert.equal(attn.tone, "attention");
    assert.equal(attn.href, "/category");
  });
});

describe("homeMetricHeadline", () => {
  const kpi: ApiKpiResponse = {
    active_stores_monitored: 1,
    total_stores: 1,
    total_on_shelf_units: 42,
    unrecognized_units: 0,
    avg_processing_time_ms: 820,
    top_50_scope_note: "",
    captures_count: 100,
    flag_threshold: 0.7,
    osa: { value: 0.875, previous: 0.835, blocked_reason: null },
    restock_rate: {
      units_per_day: 6,
      previous_units_per_day: 5,
      change_pct: 20,
      blocked_reason: null,
    },
    oos_now: { count: 1, as_of: "20261203-1000", blocked_reason: null },
  };

  it("formats Total On-Shelf Units and OSA with percentage-point delta", () => {
    const stock = homeMetricHeadline("total_stock", kpi, null);
    assert.equal(stock.valueText, "42");
    assert.equal(stock.deltaText, "1/1 stores");

    const osa = homeMetricHeadline("osa", kpi, null);
    assert.equal(osa.valueText, "87.5%");
    assert.equal(osa.deltaText, "+4.0 pts");
    assert.equal(osa.deltaTone, "up");
  });
});

describe("Home on the newer website", () => {
  it("does not call a product whose place is not in view out of stock", () => {
    const hidden: HomeSearchProduct = { ...PRODUCTS[1], id: "sku-hidden", notInView: true, stockStatus: "NOT_IN_VIEW" };
    const oos = filterHomeSearch("status:oos", [...PRODUCTS, hidden], STORES, true);
    assert.deepEqual(
      oos.products.map((p) => p.id),
      ["sku-th-1"]
    );
  });

  it("sends frames waiting to be labelled to the Label page, which only the team is offered", () => {
    const pill = buildHomeStatusPill({
      isApproved: true,
      canLabel: true,
      skuCount: 16,
      displays: [],
      pendingReviewCount: 0,
      pendingAuditCount: 2,
    });
    assert.equal(pill.href, "/label");

    const goTeam = filterHomeSearch("go:", PRODUCTS, STORES, true);
    assert.deepEqual(
      goTeam.pages.map((p) => p.href),
      ["/dashboard", "/category", "/model", "/label", "/settings"]
    );
    const goViewer = filterHomeSearch("go:", PRODUCTS, STORES, false);
    assert.deepEqual(
      goViewer.pages.map((p) => p.href),
      ["/dashboard", "/category", "/settings"]
    );
  });

  it("lists as out of stock only what the backend calls out of stock", () => {
    // off the shelf plan the backend gives no stock status: 0 units there is not out of stock
    const offPlan: HomeSearchProduct = {
      ...PRODUCTS[0],
      id: "sku-off-plan",
      name: "Vinamilk 100% 180ml",
      units: 0,
      stockStatus: null,
    };
    const low: HomeSearchProduct = { ...PRODUCTS[0], id: "sku-low", units: 1, stockStatus: "LOW" };
    const hidden: HomeSearchProduct = { ...PRODUCTS[1], id: "sku-hidden", notInView: true, stockStatus: "NOT_IN_VIEW" };
    for (const team of [true, false]) {
      for (const q of ["status:oos", "status:out-of-stock", "status:empty"]) {
        const res = filterHomeSearch(q, [offPlan, ...PRODUCTS, low, hidden], STORES, team);
        assert.deepEqual(
          res.products.map((p) => p.id),
          ["sku-th-1"],
          `${q} (team: ${team})`
        );
      }
    }
  });
});

describe("Home keeps the team's tools to the team, as Category does", () => {
  it("lets only the team filter by flagged or validated", () => {
    for (const q of ["status:flagged", "status:flag", "status:review", "status:validated", "status:ok"]) {
      assert.deepEqual(filterHomeSearch(q, PRODUCTS, STORES, false).products, [], q);
    }
    assert.deepEqual(
      filterHomeSearch("status:flagged", PRODUCTS, STORES, true).products.map((p) => p.id),
      ["sku-th-1"]
    );
    assert.deepEqual(
      filterHomeSearch("status:validated", PRODUCTS, STORES, true).products.map((p) => p.id),
      ["sku-vnm-1"]
    );
    // out of stock stays open to everyone
    assert.deepEqual(
      filterHomeSearch("status:oos", PRODUCTS, STORES, false).products.map((p) => p.id),
      ["sku-th-1"]
    );
  });

  it("finds a product by its SKU code for the team only; a viewer finds it by name", () => {
    assert.deepEqual(
      filterHomeSearch("TMP-MLK-TH", PRODUCTS, STORES, true).products.map((p) => p.id),
      ["sku-th-1"]
    );
    assert.deepEqual(filterHomeSearch("TMP-MLK-TH", PRODUCTS, STORES, false).products, []);
    assert.deepEqual(filterHomeSearch("sku:TMP-MLK", PRODUCTS, STORES, false).products, []);
    assert.deepEqual(
      filterHomeSearch("sku:TH true", PRODUCTS, STORES, false).products.map((p) => p.id),
      ["sku-th-1"]
    );
  });

  it("does not offer a viewer the flagged and validated filter or SKU codes in the search tips", () => {
    assert.equal(homeSearchTips(true), HOME_SEARCH_TIPS);
    const viewer = homeSearchTips(false);
    assert.deepEqual(
      viewer.map((t) => t.prefix),
      HOME_SEARCH_TIPS.map((t) => t.prefix)
    );
    const status = viewer.find((t) => t.prefix === "status")?.description ?? "";
    assert.doesNotMatch(status, /flagged|validated/i);
    assert.match(status, /out-of-stock/);
    assert.doesNotMatch(viewer.find((t) => t.prefix === "sku")?.description ?? "", /alias/i);
    // the same list each time, so a page can keep it between renders
    assert.equal(homeSearchTips(false), viewer);
  });

  it("offers a viewer the Category page without its review queue, which only the team sees", () => {
    const viewerCategory = filterHomeSearch("go:category", PRODUCTS, STORES, false).pages.find(
      (p) => p.href === "/category"
    );
    assert.ok(viewerCategory);
    assert.doesNotMatch(viewerCategory.subtitle, /review/i);
    assert.equal(
      filterHomeSearch("go:review", PRODUCTS, STORES, false).pages.some((p) => p.href === "/category"),
      false
    );
    const teamCategory = filterHomeSearch("go:category", PRODUCTS, STORES, true).pages.find(
      (p) => p.href === "/category"
    );
    assert.match(teamCategory?.subtitle ?? "", /review queue/);
  });

  it("hides the team's recents from a viewer: Model, Label, the review queue and the flags", () => {
    // recents are kept per browser, so a viewer can find ones a team account left there
    const list: HomeRecentEntry[] = [
      { id: "attn-review", kind: "page", section: "Attention", title: "Review Queue", href: "/category" },
      { id: "attn-flagged", kind: "page", section: "Attention", title: "Flagged SKUs", href: "/category" },
      { id: "attn-audits", kind: "page", section: "Attention", title: "Model Audits", href: "/model" },
      { id: "page-label", kind: "page", section: "Label", title: "Label studio", href: "/label" },
      { id: "attn-oos", kind: "page", section: "Attention", title: "Out of Stock Now", href: "/dashboard" },
      { id: "page-category", kind: "page", section: "Category", title: "Products SKU List", href: "/category" },
      { id: "sku:x", kind: "product", section: "Category", title: "Slide Cheese 145g", productId: "x" },
    ];
    assert.deepEqual(
      visibleRecents(list, false).map((r) => r.id),
      ["attn-oos", "page-category", "sku:x"]
    );
    assert.deepEqual(
      visibleRecents(list, true).map((r) => r.id),
      ["attn-review", "attn-flagged", "attn-audits", "page-label", "attn-oos"]
    );
  });
});

describe("Home's status pill in our shell states", () => {
  const base = { canLabel: false, skuCount: 16, displays: [], pendingReviewCount: 0, pendingAuditCount: 0 };

  it("tells an account waiting for approval that it waits, and does not send it to the login page", () => {
    // signed out, the shell sends everyone to /login: Home only meets a not-approved account that is signed in
    const pill = buildHomeStatusPill({ ...base, isApproved: false });
    assert.equal(pill.text, WAITING_TEXT);
    assert.notEqual(pill.href, "/login");
    assert.equal(pill.href, "/settings");
  });

  it("says the product list could not be loaded instead of calling the system live", () => {
    const failed = buildHomeStatusPill({ ...base, isApproved: true, skuCount: 0, productsFailed: true });
    assert.equal(failed.tone, "warning");
    assert.match(failed.text, /could not be loaded/);
    assert.doesNotMatch(failed.text, /Live/);
    assert.equal(buildHomeStatusPill({ ...base, isApproved: true }).tone, "live");
  });
});
