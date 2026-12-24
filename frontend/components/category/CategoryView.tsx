"use client";

// Category: find one product and see all the camera knows about it. The team's readings to check open from here.

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ChevronDown, Search, X } from "lucide-react";
import { createApiClient, type ApiProduct, type ApiReviewQueueItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryFilterOptions, categoryOf } from "@/lib/category-ui";
import { closeWindow, findProduct, linesOf, matches, openWindow, splitList } from "@/lib/category-list";
import { count } from "@/lib/format";
import { CHECK_HREF, productHref } from "@/lib/links";
import { answerPayload, type Answer, type Reading } from "@/lib/reading-answer";
import { readingOf, shelfHeading } from "@/lib/reading-line";
import { NONE_RATED } from "@/lib/reliability-ui";
import { readingsText, readingsToCheck } from "@/lib/team-work";
import { useNow } from "@/lib/use-now";
import { useShelf } from "@/lib/use-shelf";
import { ExportCsvButton } from "@/components/common/ExportCsvButton";
import { ProductRow, ProductRowsLoading } from "@/components/common/ProductRow";
import { ReadingLine } from "@/components/common/ReadingLine";
import { Button, IconButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Select, TextField } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { CheckReadings } from "./CheckReadings";
import { ProductCard } from "./ProductCard";

/** A list this long is worth narrowing by category. */
const FILTER_OVER = 12;
/** The queue's photo links live 15 minutes. */
const LINK_OLD_MS = 10 * 60_000;

const here = () => window.location.pathname + window.location.search;

export function CategoryView() {
  const { isApproved, hasGroup, getIdToken } = useAuth();
  const team = hasGroup("field_team", "team_admin");
  const { data, failed, busy, reload } = useShelf();
  const now = useNow();
  const params = useSearchParams();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const [restOpen, setRestOpen] = useState(false);
  const [queue, setQueue] = useState<{ items: ApiReviewQueueItem[] | null; failed: boolean }>({ items: null, failed: false });
  const [rereading, setRereading] = useState(false); // someone waits on the queue: Try again, or the button
  const queueAt = useRef(0);
  const newestRead = useRef(0); // an older answer that comes late is dropped
  const closing = useRef(false); // going back takes a moment; a second close must not go back twice

  const reread = useCallback(() => {
    const call = ++newestRead.current;
    return createApiClient(getIdToken)
      .getReviewQueue()
      .then(
        ({ items }) => {
          if (call === newestRead.current) {
            queueAt.current = Date.now();
            setQueue({ items, failed: false });
          }
          return items;
        },
        () => {
          if (call === newestRead.current) setQueue((held) => ({ ...held, failed: true }));
          return null;
        }
      );
  }, [getIdToken]);

  const items = data?.items ?? [];
  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;

  // the queue is read again with every new reading of the shelf, so a card knows which readings wait for an answer
  const readAt = data ? (reading?.at ?? "") : failed ? "" : null;
  useEffect(() => {
    if (isApproved && team && readAt !== null) void reread();
  }, [isApproved, team, reread, readAt]);

  // each address of a window is closed once
  useEffect(() => {
    closing.current = false;
  }, [params]);

  const readForUser = async () => {
    setRereading(true);
    await reread();
    setRereading(false);
  };

  const send = (reading: Reading, answer: Answer) => {
    const body = answerPayload(reading, answer);
    return body ? createApiClient(getIdToken).submitCorrection(body) : Promise.reject(new Error("Nothing to save."));
  };

  const openCheck = async () => {
    const page = window.location.pathname;
    if (Date.now() - queueAt.current > LINK_OLD_MS) await readForUser();
    if (window.location.pathname !== page) return; // gone to another page while the queue was read
    openWindow(window.history, here(), CHECK_HREF);
  };

  const close = () => {
    if (closing.current) return;
    closing.current = true;
    closeWindow(window.history, here());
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
  const unrated = list.length > 0 && list.every((p) => p.reliability?.badge === "insufficient");
  const waiting = readingsToCheck(queue.items ?? []).length;
  const unmatched = data?.unrecognized_units ?? 0;

  const asked = params.get("product");
  const card = asked ? findProduct(items, asked) : null;
  const checking = team && !card && params.get("check") === "1";

  const clear = () => {
    setQuery("");
    setCategory("All");
  };

  const row = (p: ApiProduct, numbered: boolean) => (
    <ProductRow
      key={p.sku_id}
      name={p.sku_name}
      imageUrl={p.image_url}
      packType={p.pack_type}
      units={numbered ? p.unit_count : null}
      status={p.stock_status ?? null}
      badge={unrated ? null : (p.reliability?.badge ?? null)}
      notInView={
        p.not_in_view && p.stock_status === "NOT_IN_VIEW"
          ? { since: p.not_in_view.since, lastUnits: p.not_in_view.last_units, lastAt: p.not_in_view.last_at }
          : null
      }
      old={old}
      now={now}
      onOpen={() => openWindow(window.history, here(), productHref(p.sku_name))}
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
      {team && queue.failed && <LoadFailed what="The readings" busy={rereading} onRetry={() => void readForUser()} />}

      <Card title="Products" action={data && <span className="text-note text-[var(--text-muted)]">{shelfHeading(old)}</span>} flush>
        {!data ? (
          failed ? (
            <div className="p-5">
              <LoadFailed what="The products" busy={busy} onRetry={() => void reload()} />
            </div>
          ) : (
            <ProductRowsLoading />
          )
        ) : items.length === 0 ? (
          <p className="px-5 py-6 text-body text-[var(--text-muted)]">No products yet.</p>
        ) : (
          <>
            {unrated && (
              <p data-none-rated className="border-b border-[var(--border-subtle)] px-5 py-2 text-note text-[var(--text-muted)]">
                {NONE_RATED}
              </p>
            )}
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
          </>
        )}
      </Card>

      {card && (
        <ProductCard
          key={card.sku_id}
          product={card}
          products={items}
          listed={!restIds.has(card.sku_id)}
          old={old}
          readAt={reading?.at ?? null}
          now={now}
          team={team}
          queue={queue.items}
          onSend={send}
          onReread={reread}
          onClose={close}
        />
      )}
      {checking && data && queue.items && (
        <CheckReadings queue={queue.items} products={items} now={now} onSend={send} onReread={reread} onClose={close} />
      )}
    </Page>
  );
}
