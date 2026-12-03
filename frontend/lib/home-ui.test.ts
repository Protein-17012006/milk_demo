import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  buildHomeStatusPill,
  filterHomeSearch,
  homeMetricHeadline,
  parseHomeSearch,
  sortStoresWithPins,
  upsertRecentEntry,
  type HomeSearchProduct,
} from "./home-ui.ts";
import type { ApiKpiResponse, ApiStore } from "./api.ts";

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
    const hidden: HomeSearchProduct = { ...PRODUCTS[1], id: "sku-hidden", notInView: true };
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
});
