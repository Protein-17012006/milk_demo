"use client";

import React, { useEffect, useState } from "react";
import Image from "next/image";
import {
  Building2,
  Lock,
  Upload,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { createApiClient, type ApiStore } from "@/lib/api";
import { parseImportFile } from "@/lib/import-parse";
import { imageTimeText } from "@/lib/model-status";
import { ShelfPlanSection } from "./ShelfPlanSection";
import { Skeleton } from "@/components/ui/Skeleton";

// Stores come only from the live API; signed out, the list stays empty rather than claiming a status.
const FALLBACK_STORES: ApiStore[] = [];

export function SettingsView() {
  const { user, isLoading: authLoading, isApproved, hasGroup, getIdToken } = useAuth();

  const [stores, setStores] = useState<ApiStore[]>(FALLBACK_STORES);
  const [timezoneLabel, setTimezoneLabel] = useState<string>(
    "Asia/Ho_Chi_Minh (UTC+7)"
  );
  // when the store list came back: "latest image at 15:45" is worked out against this, not while drawing
  const [loadedAt, setLoadedAt] = useState<Date | null>(null);
  const [loading, setLoading] = useState(false);
  const [liveSynced, setLiveSynced] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const showToast = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(null), 2600);
  };

  useEffect(() => {
    if (!isApproved) {
      setLiveSynced(false);
      setStores(FALLBACK_STORES);
      return;
    }
    let cancelled = false;
    setLoading(true);
    const api = createApiClient(getIdToken);
    api
      .getSettings()
      .then((res) => {
        if (cancelled) return;
        setStores(res.stores.length > 0 ? res.stores : FALLBACK_STORES);
        setTimezoneLabel(res.timezone.value);
        setLiveSynced(true);
        // the settings answer lists the stores without their latest image: the store list has it
        return api.getStores().then((list) => {
          if (cancelled) return;
          setStores(list.items);
          setLoadedAt(new Date());
        });
      })
      .catch(() => {
        // fallback cleanly
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isApproved, getIdToken]);

  // Both catalogs are imported the same way: read the file into rows, send them, say how many went in.
  const importFile = async (
    e: React.ChangeEvent<HTMLInputElement>,
    send: (items: Record<string, unknown>[]) => Promise<void>,
    done: (count: number) => string
  ) => {
    const input = e.target;
    const file = input.files?.[0];
    if (!file) return;
    try {
      if (!isApproved || !hasGroup("team_admin")) {
        showToast("Your account cannot import files.");
        return;
      }
      const items = parseImportFile(file.name, await file.text());
      if (items.length === 0) {
        showToast("The file has no rows.");
        return;
      }
      await send(items);
      showToast(done(items.length));
    } catch (err) {
      showToast(err instanceof Error ? err.message : "The file could not be imported.");
    } finally {
      input.value = ""; // the same file can be chosen again after a fix
    }
  };

  const handleImportStoreFile = (e: React.ChangeEvent<HTMLInputElement>) =>
    importFile(
      e,
      async (items) => {
        const api = createApiClient(getIdToken);
        await api.importStoreList(items);
        setStores((await api.getStores()).items);
      },
      (n) => `Imported ${n} ${n === 1 ? "store" : "stores"}.`
    );

  const handleImportSkuFile = (e: React.ChangeEvent<HTMLInputElement>) =>
    importFile(
      e,
      async (items) => {
        await createApiClient(getIdToken).importSkuMaster(items);
      },
      (n) => `Imported ${n} ${n === 1 ? "product" : "products"} into the SKU master.`
    );

  return (
    <div className="min-h-full w-full bg-[var(--canvas-bg)] text-[var(--text-primary)]">
      <div className="mx-auto w-full max-w-[1200px] space-y-6 px-5 py-7 md:px-8">
        {/* Page Header */}
        <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-[24px] font-medium leading-tight tracking-[-0.02em] text-[var(--text-primary)]">
              Settings
            </h1>
            <p className="mt-1 text-[13px] font-normal text-[var(--text-secondary)]">
              Your account, the stores and the shelf plan.
            </p>
          </div>
        </header>

        <div className="space-y-6">
          {/* Section 1: the account (read-only) */}
          <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-6">
            <div className="flex flex-wrap items-center gap-4 border-b border-[var(--border-subtle)] pb-4">
              <div className="flex h-[44px] w-[44px] items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)]">
                <Image
                  src="/images/logo-database.png"
                  alt="Workspace logo"
                  width={26}
                  height={26}
                  className="h-[26px] w-[26px] object-contain"
                />
              </div>
              <div className="min-w-0 flex-1">
                <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">
                  Account
                </h2>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-[var(--surface-pill)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-secondary)]">
                <Lock className="h-3 w-3" />
                Read-only
              </span>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <p className="text-[12px] font-medium text-[var(--text-secondary)]">
                  Email
                </p>
                <p className="mt-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3 py-2 text-[13.5px] font-medium text-[var(--text-primary)]">
                  {user?.email || "Not signed in"}
                </p>
              </div>
              <div>
                <p className="text-[12px] font-medium text-[var(--text-secondary)]">
                  Groups
                </p>
                <div className="mt-1 flex min-h-[38px] flex-wrap items-center gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3 py-1.5">
                  {user && user.groups.length > 0 ? (
                    user.groups.map((grp) => (
                      <span
                        key={grp}
                        className="rounded-full bg-[var(--cta-soft-bg)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--cta-soft-text)]"
                      >
                        {grp}
                      </span>
                    ))
                  ) : (
                    <span className="text-[13px] text-[var(--text-muted)]">
                      {user ? "Waiting for approval" : "—"}
                    </span>
                  )}
                </div>
              </div>
            </div>
          </section>

          {/* The shelf plan per store (opening hours and expected SKUs) comes first: it is what an administrator
              opens Settings for, and the Dashboard's shelf numbers follow it */}
          {isApproved && liveSynced && (
            <ShelfPlanSection
              stores={stores}
              getIdToken={getIdToken}
              isAdmin={hasGroup("team_admin")}
              showToast={showToast}
            />
          )}

          {/* The stores (store list; an administrator imports the catalogs here) */}
          <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
              <div className="flex items-center gap-2.5">
                <Building2 className="h-[18px] w-[18px] text-[var(--cta-bg)]" />
                <div>
                  <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">
                    Monitored Stores ({stores.length})
                  </h2>
                  <p className="text-[12.5px] text-[var(--text-secondary)]">
                    The stores this site monitors.
                  </p>
                </div>
              </div>

              {hasGroup("team_admin") && (
                <div className="flex flex-wrap items-center gap-2">
                  <label
                    title="A .json or .csv file of stores"
                    className="inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)]"
                  >
                    <Upload className="h-3.5 w-3.5 text-[var(--cta-bg)]" />
                    <span>Import Store List</span>
                    <input
                      type="file"
                      accept=".json,.csv"
                      data-import="store-list"
                      onChange={(e) => void handleImportStoreFile(e)}
                      className="hidden"
                    />
                  </label>
                  <label
                    title="A .json or .csv file of products: SKU names, barcodes, pack sizes, categories"
                    className="inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)]"
                  >
                    <Upload className="h-3.5 w-3.5 text-[var(--cta-bg)]" />
                    <span>Import SKU Master</span>
                    <input
                      type="file"
                      accept=".json,.csv"
                      data-import="sku-master"
                      onChange={(e) => void handleImportSkuFile(e)}
                      className="hidden"
                    />
                  </label>
                </div>
              )}
            </div>

            <div className="mt-2 divide-y divide-[var(--border-subtle)]">
              {authLoading || loading ? (
                Array.from({ length: 2 }).map((_, i) => (
                  <div key={i} className="flex items-center justify-between gap-3 py-3.5">
                    <div className="space-y-1.5">
                      <Skeleton className="h-[14px] w-[190px]" />
                      <Skeleton className="h-[12px] w-[260px]" />
                    </div>
                    <Skeleton className="h-[22px] w-[62px] rounded-full" />
                  </div>
                ))
              ) : stores.length === 0 ? (
                <p className="py-3.5 text-[12.5px] text-[var(--text-muted)]">
                  {isApproved ? "No stores to show." : "The stores appear once your account is approved."}
                </p>
              ) : (
                stores.map((st) => (
                <div
                  key={st.store_id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3.5"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[12px] font-medium text-[var(--cta-soft-text)]">
                        {st.store_id}
                      </span>
                      <span className="text-[13.5px] font-medium text-[var(--text-primary)]">
                        {st.store_name}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[12px] text-[var(--text-secondary)]">
                      {st.district || "Ho Chi Minh City"} &middot; Camera:{" "}
                      <code className="font-mono text-[var(--text-primary)]">{st.camera_id || "CAM-S01-A"}</code>
                      {st.last_capture_timestamp && loadedAt && (
                        <> &middot; Latest image at {imageTimeText(st.last_capture_timestamp, loadedAt)}</>
                      )}
                    </p>
                  </div>

                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11.5px] font-medium ${
                      st.has_recent_capture
                        ? "bg-[var(--success-bg)] text-[var(--success-text)]"
                        : "bg-[var(--surface-pill)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {st.has_recent_capture ? "Active" : st.status || "Standby"}
                  </span>
                </div>
                ))
              )}
            </div>
          </section>

          <p data-timezone-note className="px-1 text-[12px] text-[var(--text-muted)]">
            Every time on this site and in the CSV files is in {timezoneLabel}.
          </p>
        </div>
      </div>

      {toastMsg && (
        <div className="fixed bottom-5 right-16 z-50 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-2.5 text-[12.5px] font-medium text-[var(--text-primary)] shadow-lg">
          {toastMsg}
        </div>
      )}
    </div>
  );
}
