"use client";

import React, { useEffect, useMemo, useState } from "react";
import { ApiError, createApiClient, type ApiProduct, type ApiShelfPlan, type ApiStore } from "@/lib/api";
import { notSeenChosen } from "@/lib/shelf-plan-ui";
import { Skeleton } from "@/components/ui/Skeleton";

type Client = ReturnType<typeof createApiClient>;

const ERRORS: Record<string, string> = {
  INVALID_HOURS: "Opening hours must be HH:MM, with closing after opening.",
  UNKNOWN_SKU: "One of the chosen SKUs is not in the SKU Master.",
  INVALID_SKUS: "The SKU list could not be read.",
  FORBIDDEN: "Only an administrator can change the shelf plan.",
};

function StorePlan({
  store,
  products,
  api,
  isAdmin,
  showToast,
}: {
  store: ApiStore;
  products: ApiProduct[];
  api: Client;
  isAdmin: boolean;
  showToast: (msg: string) => void;
}) {
  const [plan, setPlan] = useState<ApiShelfPlan | null>(null);
  const [openTime, setOpenTime] = useState("");
  const [closeTime, setCloseTime] = useState("");
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [saving, setSaving] = useState(false);

  const adopt = (p: ApiShelfPlan) => {
    setPlan(p);
    setOpenTime(p.open_time ?? "");
    setCloseTime(p.close_time ?? "");
    setSelected(new Set(p.expected_skus));
  };

  useEffect(() => {
    let cancelled = false;
    api
      .getShelfPlan(store.store_id)
      .then((p) => {
        if (!cancelled) adopt(p);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [api, store.store_id]);

  const suggested = useMemo(() => new Set(plan?.suggested.map((s) => s.sku_id) ?? []), [plan]);
  // Chosen but not seen clearly lately: once saved, each counts as out of stock until the camera reads it
  const notSeen = useMemo(() => new Set(notSeenChosen(selected, suggested)), [selected, suggested]);
  const groups = useMemo(() => {
    const byLine = new Map<string, ApiProduct[]>();
    for (const p of products) {
      const line = `${p.brand ?? "Other"} · ${p.subcategory ?? p.category ?? "Other"}`;
      byLine.set(line, [...(byLine.get(line) ?? []), p]);
    }
    return [...byLine.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [products]);

  const toggle = (sku: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(sku)) next.delete(sku);
      else next.add(sku);
      return next;
    });

  const save = async () => {
    setSaving(true);
    try {
      adopt(await api.saveShelfPlan(store.store_id, { open_time: openTime, close_time: closeTime, expected_skus: [...selected] }));
      showToast("Saved. The last 15 days are recomputed in the next few minutes.");
    } catch (err) {
      showToast(err instanceof ApiError ? (ERRORS[err.code] ?? err.message) : "Could not save the shelf plan.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section data-shelf-plan={store.store_id} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-6">
      <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">
        Shelf plan for {store.store_name}
      </h2>
      <p className="mt-1 max-w-[78ch] text-[12.5px] leading-[1.5] text-[var(--text-secondary)]">
        Opening hours and the SKUs this store should have on the shelf. The Dashboard counts on-shelf availability,
        out-of-stock and restocks only inside these hours and only for these SKUs.
      </p>
      {plan === null ? (
        <div className="mt-3 space-y-4" aria-label="Loading shelf plan">
          <Skeleton className="h-[14px] w-[320px]" />
          <div className="flex flex-wrap gap-4">
            <div className="space-y-1.5">
              <Skeleton className="h-[12px] w-[82px]" />
              <Skeleton className="h-10 w-[124px] rounded-xl" />
            </div>
            <div className="space-y-1.5">
              <Skeleton className="h-[12px] w-[82px]" />
              <Skeleton className="h-10 w-[124px] rounded-xl" />
            </div>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {Array.from({ length: 2 }).map((_, i) => (
              <div key={i} className="space-y-2.5 rounded-xl border border-[var(--border-subtle)] p-3.5">
                <Skeleton className="h-[14px] w-[140px]" />
                <Skeleton className="h-[13px] w-[85%]" />
                <Skeleton className="h-[13px] w-[78%]" />
                <Skeleton className="h-[13px] w-[82%]" />
              </div>
            ))}
          </div>
        </div>
      ) : (
        <>
          <p data-shelf-plan-source className="mt-2 text-[12px] text-[var(--text-secondary)]">
            {plan.source === "suggested"
              ? "Automatic until an administrator saves this list: the SKUs seen clearly in the last 7 days."
              : `Saved by ${plan.updated_by ?? "—"} on ${plan.updated_at?.slice(0, 16).replace("T", " ") ?? "—"}.`}
            {!plan.open_time && " Opening hours are not set, so shelf numbers are off for this store."}
          </p>

          <div className="mt-4 flex flex-wrap items-end gap-4">
            <label className="flex flex-col gap-1 text-[12px] text-[var(--text-secondary)]">
              Opens (UTC+7)
              <input
                type="time"
                aria-label="Opens"
                value={openTime}
                disabled={!isAdmin}
                onChange={(e) => setOpenTime(e.target.value)}
                className="h-10 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13.5px] text-[var(--text-primary)] focus:border-[var(--text-muted)] focus:outline-none disabled:opacity-60"
              />
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-[var(--text-secondary)]">
              Closes (UTC+7)
              <input
                type="time"
                aria-label="Closes"
                value={closeTime}
                disabled={!isAdmin}
                onChange={(e) => setCloseTime(e.target.value)}
                className="h-10 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13.5px] text-[var(--text-primary)] focus:border-[var(--text-muted)] focus:outline-none disabled:opacity-60"
              />
            </label>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            {groups.map(([line, skus]) => (
              <fieldset key={line} className="rounded-xl border border-[var(--border-subtle)] p-3.5">
                <legend className="px-1 text-[12.5px] font-medium text-[var(--text-secondary)]">{line}</legend>
                {skus.map((p) => (
                  <label key={p.sku_id} className="flex items-start gap-2 py-1 text-[12.5px] text-[var(--text-primary)]">
                    <input
                      type="checkbox"
                      data-sku={p.sku_id}
                      checked={selected.has(p.sku_id)}
                      disabled={!isAdmin}
                      onChange={() => toggle(p.sku_id)}
                      className="mt-[3px] accent-[var(--cta-bg)]"
                    />
                    <span>
                      {p.sku_name}
                      {suggested.has(p.sku_id) && (
                        <span className="ml-2 rounded-full bg-[var(--success-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--success-text)]">
                          Seen in the last 7 days
                        </span>
                      )}
                      {notSeen.has(p.sku_id) && (
                        <span
                          data-not-seen={p.sku_id}
                          className="ml-2 rounded-full bg-[var(--cta-soft-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--cta-soft-text)]"
                        >
                          Not seen in the last 7 days
                        </span>
                      )}
                    </span>
                  </label>
                ))}
              </fieldset>
            ))}
          </div>

          {isAdmin && notSeen.size > 0 && (
            <p
              data-not-seen-warning
              role="status"
              className="mt-4 max-w-[78ch] rounded-xl border border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-3.5 py-2.5 text-[12.5px] leading-[1.5] text-[var(--cta-soft-text)]"
            >
              {notSeen.size === 1
                ? "1 chosen product was not seen clearly in the last 7 days. Once saved, it shows"
                : `${notSeen.size} chosen products were not seen clearly in the last 7 days. Once saved, each shows`}{" "}
              as out of stock until the camera reads it, so add a product to the plan only after the model counts it.
            </p>
          )}

          {isAdmin ? (
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setSelected(new Set(suggested))}
                className="inline-flex h-9 items-center justify-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-4 text-[13px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer"
              >
                Use suggestion
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void save()}
                className="inline-flex h-9 items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] disabled:opacity-50 cursor-pointer"
              >
                Save shelf plan
              </button>
            </div>
          ) : (
            <p className="mt-4 text-[12px] text-[var(--text-muted)]">Only an administrator can change the shelf plan.</p>
          )}
        </>
      )}
    </section>
  );
}

/** Settings: each store's opening hours and expected SKUs, which the Dashboard's shelf numbers depend on. */
export function ShelfPlanSection({
  stores,
  getIdToken,
  isAdmin,
  showToast,
}: {
  stores: ApiStore[];
  getIdToken: Parameters<typeof createApiClient>[0];
  isAdmin: boolean;
  showToast: (msg: string) => void;
}) {
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [products, setProducts] = useState<ApiProduct[]>([]);

  useEffect(() => {
    let cancelled = false;
    api
      .getProducts()
      .then((res) => {
        if (!cancelled) setProducts(res.items);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [api]);

  return (
    <>
      {stores.map((store) => (
        <StorePlan key={store.store_id} store={store} products={products} api={api} isAdmin={isAdmin} showToast={showToast} />
      ))}
    </>
  );
}
