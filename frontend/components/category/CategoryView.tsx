"use client";

// Category: find one product and see all the camera knows about it. The team's readings to check open from here.

import React, { useState } from "react";
import { useSearchParams } from "next/navigation";
import { ChevronDown, Search, X } from "lucide-react";
import { createApiClient, type ApiProduct } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryFilterOptions, categoryOf } from "@/lib/category-ui";
import { findProduct, linesOf, matches, openWindow, splitList } from "@/lib/category-list";
import { count } from "@/lib/format";
import { returnHome } from "@/lib/home-work";
import { CHECK_HREF } from "@/lib/links";
import { readingOf, shelfHeading } from "@/lib/reading-line";
import { listReliability } from "@/lib/reliability-ui";
import { readingsText, readingsToCheck } from "@/lib/team-work";
import { useNow } from "@/lib/use-now";
import { useReviewQueue } from "@/lib/use-review-queue";
import { useShelf, useShelfChanges, useShelfRows } from "@/lib/use-shelf";
import { ExportCsvButton } from "@/components/common/ExportCsvButton";
import { ProductRow, ProductRowsLoading } from "@/components/common/ProductRow";
import { ReadingLine } from "@/components/common/ReadingLine";
import { Button, IconButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Select, TextField } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { CheckReadings } from "./CheckReadings";
import { openProduct, ProductWindow, useCloseWindow, useSendAnswer } from "./ProductWindow";

/** A list this long is worth narrowing by category. */
const FILTER_OVER = 12;

export function CategoryView() {
  const { isApproved, hasGroup, getIdToken } = useAuth();
  const team = hasGroup("field_team", "team_admin");
  const { data, failed, busy, reload } = useShelf();
  const changes = useShelfChanges();
  const now = useNow();
  const params = useSearchParams();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const [restOpen, setRestOpen] = useState(false);
  const [rereading, setRereading] = useState(false); // someone waits on the queue: Try again, or the button
  const { seenOf } = useShelfRows();
  const close = useCloseWindow();
  const send = useSendAnswer();

  const items = data?.items ?? [];
  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;

  const queue = useReviewQueue(isApproved && team, data ? (reading?.at ?? "") : failed ? "" : null);
  const readForUser = async () => {
    setRereading(true);
    await queue.reread();
    setRereading(false);
  };

  // one press asks for everything that failed, whichever part it stands beside
  const retry = () => {
    if (failed) void reload();
    if (changes.failed) void changes.reload();
    if (queue.failed) void readForUser();
  };

  const openCheck = async () => {
    const page = window.location.pathname;
    if (queue.isOld()) await readForUser();
    if (window.location.pathname !== page) return; // gone to another page while the queue was read
    openWindow(window.history, page + window.location.search, CHECK_HREF);
  };

  // opened by the button here it closes over this page, by a line of Home it goes back there
  const closeCheck = () => {
    const own = (window.history.state as { fromList?: boolean } | null)?.fromList;
    if (own || !returnHome("readings")) close();
  };

  const { list, rest } = splitList(items);
  const old = reading?.old ?? false;
  const searching = query.trim() !== "";
  const filterable = list.length > FILTER_OVER;
  const inCategory = (p: ApiProduct) => !filterable || category === "All" || categoryOf(p.category) === category;
  const found = (of: ApiProduct[]) => of.filter((p) => inCategory(p) && matches(p, query, team));
  // a search looks through the whole catalogue, so nothing hides behind the closed row
  const lines = linesOf(found(searching ? items : list));
  const more = searching ? [] : rest.filter(inCategory);
  const reliability = listReliability(list.map((p) => p.reliability?.badge));
  const waiting = readingsToCheck(queue.items ?? []).length;
  const unmatched = data?.unrecognized_units ?? 0;

  const asked = params.get("product");
  const checking = team && !(asked && findProduct(items, asked)) && params.get("check") === "1";

  const clear = () => {
    setQuery("");
    setCategory("All");
  };

  const row = (p: ApiProduct, numbered: boolean) => (
    <ProductRow
      key={p.sku_id}
      name={p.sku_name}
      imageUrl={p.image_url}
      units={numbered ? p.unit_count : null}
      status={p.stock_status ?? null}
      seen={seenOf(p)}
      notInView={
        p.not_in_view && p.stock_status === "NOT_IN_VIEW"
          ? { since: p.not_in_view.since, lastUnits: p.not_in_view.last_units, lastAt: p.not_in_view.last_at }
          : null
      }
      old={old}
      now={now}
      onOpen={() => openProduct(p.sku_name)}
    />
  );

  const restIds = new Set(rest.map((p) => p.sku_id));

  return (
    <Page
      title="Category"
      line={data || !failed ? <ReadingLine reading={reading} /> : null}
      action={
        <ExportCsvButton
          kind="cv-output"
          lastReading={reading ? reading.at : undefined}
          request={(kind, range) => createApiClient(getIdToken).exportCsvLink(kind, range)}
        />
      }
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <TextField
          label="Search products"
          hideLabel
          placeholder="Search products"
          icon={Search}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          end={query && <IconButton label="Clear search" icon={X} onClick={() => setQuery("")} className="-mr-2" />}
          className="w-full sm:w-[360px]"
        />
        {filterable && (
          <Select
            label="Category"
            options={categoryFilterOptions(list.map((p) => categoryOf(p.category))).map((name) => ({
              value: name,
              label: name === "All" ? "All categories" : name,
            }))}
            value={category}
            onChange={setCategory}
            className="w-full sm:w-52"
          />
        )}
        {team && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-body text-[var(--text-secondary)] sm:ml-auto">
            {waiting > 0 && (
              <Button data-readings-waiting={waiting} busy={rereading} onClick={() => void openCheck()}>
                {readingsText(waiting)}
              </Button>
            )}
            {unmatched > 0 && <span>{count(unmatched, "unit")} on the shelf matched no SKU</span>}
          </div>
        )}
      </div>
      {team && queue.failed ? (
        <LoadFailed what="The readings" busy={rereading} onRetry={retry} />
      ) : (
        // without the changes a product to check cannot be told from one that ran out
        changes.failed && !changes.data && items.some((p) => p.stock_status === "OOS") && <LoadFailed what="What changed" busy={changes.busy} onRetry={retry} />
      )}

      <Card title="Products" action={data && <span className="text-note text-[var(--text-muted)]">{shelfHeading(old)}</span>} flush>
        {!data ? (
          failed ? (
            <div className="p-5">
              <LoadFailed what="The products" busy={busy} onRetry={retry} />
            </div>
          ) : (
            <ProductRowsLoading />
          )
        ) : items.length === 0 ? (
          <p className="px-5 py-6 text-body text-[var(--text-muted)]">No products yet.</p>
        ) : (
          <>
            {lines.map((line) => (
              <section key={line.label} className="border-b border-[var(--border-subtle)] last:border-b-0">
                <h3 className="flex items-baseline justify-between gap-3 bg-[var(--surface-subtle)] px-5 py-1.5 text-note font-medium text-[var(--text-secondary)]">
                  <span>{line.label}</span>
                  {line.units !== null && <span className="shrink-0 tabular-nums">{count(line.units, "unit")}</span>}
                </h3>
                <ul className="divide-y divide-[var(--border-subtle)]">{line.items.map((p) => row(p, !restIds.has(p.sku_id)))}</ul>
              </section>
            ))}
            {lines.length === 0 && (searching || more.length === 0) && (
              <div className="flex flex-wrap items-center gap-3 px-5 py-6 text-body text-[var(--text-muted)]">
                No product matches.
                <Button onClick={clear}>
                  Clear search
                </Button>
              </div>
            )}
            {more.length > 0 && (
              <>
                <button
                  type="button"
                  data-off-plan
                  aria-expanded={restOpen}
                  onClick={() => setRestOpen((open) => !open)}
                  className="flex min-h-11 w-full cursor-pointer items-center gap-2 px-5 py-2 text-left text-body font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <ChevronDown className={`h-4 w-4 shrink-0 transition-transform ${restOpen ? "" : "-rotate-90"}`} />
                  {count(more.length, "more product")}, not on this store&apos;s shelf plan
                </button>
                {restOpen && (
                  <ul className="divide-y divide-[var(--border-subtle)] border-t border-[var(--border-subtle)]">
                    {more.map((p) => row(p, false))}
                  </ul>
                )}
              </>
            )}
            {reliability && (
              <p data-list-reliability className="border-t border-[var(--border-subtle)] px-5 py-2 text-note text-[var(--text-muted)]">
                {reliability}
              </p>
            )}
          </>
        )}
      </Card>

      <ProductWindow queue={queue} />
      {checking && data && queue.items && (
        <CheckReadings queue={queue.items} products={items} now={now} onSend={send} onReread={queue.reread} onClose={closeCheck} />
      )}
    </Page>
  );
}
