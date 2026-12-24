"use client";

// One store in Settings: its city, its cameras' last readings, its opening hours and shelf plan, to read. An
// administrator opens the editor in its place.

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed, Notice } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import type { ApiProduct, ApiShelfPlan, ApiStore, createApiClient } from "@/lib/api";
import { count } from "@/lib/format";
import { cameraText, readingOf } from "@/lib/reading-line";
import { planGroups, planLines } from "@/lib/shelf-plan-ui";
import { timeText } from "@/lib/time";
import { useShelfRenewal, type Shelf } from "@/lib/use-shelf";
import { StorePlanEditor } from "./StorePlanEditor";

interface StoreCardProps {
  store: ApiStore;
  shelf: Shelf;
  api: ReturnType<typeof createApiClient>;
  now: Date;
  isAdmin: boolean;
  isTeam: boolean;
  /** Goes up after an import: the plan is read again. */
  version: number;
  editing: boolean;
  /** Another store is being edited: one at a time. */
  locked: boolean;
  onEdit: () => void;
  onClose: () => void;
}

export function StoreCard({ store, shelf, api, now, isAdmin, isTeam, version, editing, locked, onEdit, onClose }: StoreCardProps) {
  const [{ plan, failed }, setState] = useState<{ plan: ApiShelfPlan | null; failed: boolean }>({ plan: null, failed: false });
  const [attempt, setAttempt] = useState(0);
  const [saved, setSaved] = useState(false);
  const [opening, setOpening] = useState(false);
  const savedNote = useRef<HTMLDivElement>(null);
  const renewShelf = useShelfRenewal();

  // the button that saved is at the foot of the editor, which may be far below the top of the card
  useEffect(() => {
    if (saved) savedNote.current?.scrollIntoView({ block: "nearest" });
  }, [saved]);

  useEffect(() => {
    let cancelled = false;
    api.getShelfPlan(store.store_id).then(
      (p) => {
        if (!cancelled) setState({ plan: p, failed: false });
      },
      () => {
        if (!cancelled) setState((s) => ({ ...s, failed: true }));
      }
    );
    return () => {
      cancelled = true;
    };
  }, [api, store.store_id, version, attempt]);

  // another administrator may have saved since this page was opened: Edit starts from the plan as it is now
  const edit = async () => {
    setSaved(false);
    setOpening(true);
    try {
      setState({ plan: await api.getShelfPlan(store.store_id), failed: false });
      onEdit();
    } catch {
      setState((s) => ({ ...s, failed: true }));
    }
    setOpening(false);
  };

  const products = shelf.data?.items;
  const displays = (shelf.data?.displays ?? []).filter((d) => d.store_id === store.store_id);
  const cameras = [...new Set([...displays.map((d) => d.camera_id), ...(store.camera_id ? [store.camera_id] : [])])].sort();

  return (
    <Card
      data-shelf-plan={store.store_id}
      title={store.store_name}
      note={
        <>
          <p>{store.district || "—"}</p>
          {!products ? (
            !shelf.failed && <Skeleton className="mt-1 h-[14px] w-[240px]" />
          ) : cameras.length === 0 ? (
            <p>Camera —</p>
          ) : (
            cameras.map((id) => {
              const display = displays.find((d) => d.camera_id === id);
              const { old } = readingOf(display ? [display] : [], now);
              return (
                <p key={id} className={old ? "text-[var(--cta-soft-text)]" : ""}>
                  {cameraText(id, display, now)}
                </p>
              );
            })
          )}
        </>
      }
      action={
        isAdmin && !editing && plan && products ? (
          <Button disabled={locked} busy={opening} onClick={() => void edit()}>
            Edit
          </Button>
        ) : null
      }
    >
      <div className="space-y-3">
        {saved && <Notice ref={savedNote}>Saved. The last 15 days are being worked out again.</Notice>}
        {!products && shelf.failed && <LoadFailed what="The shelf" onRetry={() => void shelf.reload()} />}
        {failed && <LoadFailed what="The shelf plan" onRetry={() => setAttempt((n) => n + 1)} />}
        {!plan ? (
          !failed && (
            <div className="space-y-2" aria-busy="true">
              <Skeleton className="h-[14px] w-[200px]" />
              <Skeleton className="h-[14px] w-[280px] max-w-full" />
              <Skeleton className="h-[14px] w-[240px]" />
            </div>
          )
        ) : editing && products ? (
          <StorePlanEditor
            storeId={store.store_id}
            plan={plan}
            products={products}
            api={api}
            onSaved={(p) => {
              setState({ plan: p, failed: false });
              setSaved(true);
              renewShelf(); // the other pages show the plan as it is now
              onClose();
            }}
            onCancel={onClose}
          />
        ) : (
          <PlanToRead plan={plan} products={products} now={now} isAdmin={isAdmin} isTeam={isTeam} />
        )}
      </div>
    </Card>
  );
}

const ROW = "grid gap-x-4 gap-y-0.5 sm:grid-cols-[120px_minmax(0,1fr)]";
const LABEL = "text-[var(--text-secondary)]";

function PlanToRead({
  plan,
  products,
  now,
  isAdmin,
  isTeam,
}: {
  plan: ApiShelfPlan;
  /** undefined while the product list is not there: the names wait for it. */
  products: ApiProduct[] | undefined;
  now: Date;
  isAdmin: boolean;
  isTeam: boolean;
}) {
  const groups = useMemo(() => (products ? planGroups(products, plan) : null), [products, plan]);
  const size = plan.expected_skus.length;
  const names = (list: { sku_name: string }[]) => list.map((p) => p.sku_name).join(", ");

  return (
    <dl className="space-y-2 text-body">
      <div className={ROW}>
        <dt className={LABEL}>Opening hours</dt>
        <dd>
          {plan.open_time && plan.close_time
            ? `${plan.open_time} to ${plan.close_time}`
            : "Not set. Shelf numbers are off for this store until an administrator sets them."}
        </dd>
      </div>
      <div className={ROW}>
        <dt className={LABEL}>Shelf plan</dt>
        <dd className="min-w-0 space-y-1 break-words">
          <p>{count(size, "product")}</p>
          {groups &&
            planLines(groups.onPlan).map((line) =>
              size > 12 ? (
                <details key={line.label}>
                  <summary className="cursor-pointer py-1 max-md:py-2.5">
                    {line.label} ({line.products.length})
                  </summary>
                  <p className="pl-4 text-[var(--text-secondary)]">{names(line.products)}</p>
                </details>
              ) : (
                <p key={line.label} className="pl-3">
                  <span className="text-[var(--text-secondary)]">{line.label}:</span> {names(line.products)}
                </p>
              )
            )}
          {plan.source === "suggested" && (
            <p data-shelf-plan-source className="text-[var(--text-secondary)]">
              {size > 0
                ? "Automatic list: the products seen in the last 7 days."
                : "Automatic list: no product was seen in the last 7 days."}
            </p>
          )}
          <p className="text-note text-[var(--text-muted)]">
            Availability, out of stock and restocks count only these products, in these hours.
          </p>
          {isTeam && plan.updated_by && plan.updated_at && (
            <p data-shelf-plan-source className="break-all text-note text-[var(--text-muted)]">
              Saved by {plan.updated_by}, {timeText(plan.updated_at, now)}
            </p>
          )}
        </dd>
      </div>
      {isAdmin && groups && groups.seen.length > 0 && (
        <p className="break-words text-[var(--text-secondary)]">
          Seen in the last 7 days, not on the plan: {names(groups.seen)}
        </p>
      )}
    </dl>
  );
}
