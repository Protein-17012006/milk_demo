"use client";

// The whole period, a card under the shelf. Folded it is one sentence and its small line. Opened: which period, its four
// figures, the days of the one that is chosen, how often each product ran out, and the photo log to take away. What only the
// open part shows is read when it is opened.

import React, { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import type { ApiExportLink, ApiKpiResponse, ApiShelfEventsResponse, ApiTrendsResponse, createApiClient } from "@/lib/api";
import { changeSlot, stripSlots } from "@/lib/day-strip";
import type { ExportKind, ExportRange } from "@/lib/export-ui";
import { DEFAULT_DAYS, emptyPeriodText, hasLine, measuredText, nothingMeasured, PERIODS, periodFigures, type PeriodTab } from "@/lib/over-time";
import { periodLine } from "@/lib/period-line";
import { trendRows } from "@/lib/trend-rows";
import { usePeriodChanges } from "@/lib/use-changes";
import { useRead, type Read } from "@/lib/use-read";
import { ExportCsvButton } from "@/components/common/ExportCsvButton";
import { Button, FOCUS, FOCUS_INSIDE } from "@/components/ui/Button";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { PeriodSpark } from "./PeriodSpark";
import { ProductTable } from "./ProductTable";
import { TrendChart } from "./TrendChart";

interface WholePeriodProps {
  api: ReturnType<typeof createApiClient>;
  days: number;
  onDays: (days: number) => void;
  /** "" for every category. */
  category: string;
  onCategory: (category: string) => void;
  categories: string[];
  kpi: Read<ApiKpiResponse>;
  /** Reads again what could not be read. */
  onRetry: () => void;
  /** How often products were in stock on each of the last 14 days, of every category: the page has read it already. */
  shares: Read<ApiTrendsResponse>;
  /** The newest changes of the same 14 days, and a stamp that moves when they are read anew. */
  newest: ApiShelfEventsResponse | null;
  newestStamp: string;
  stamp: string;
  /** Opens the changes of a day. */
  onDay: (day: string) => void;
  /** The time of the shelf's last reading, ISO in UTC+7; undefined while it is not known. */
  lastReading: string | null | undefined;
  now: Date;
  requestExport: (kind: ExportKind, range: ExportRange) => Promise<ApiExportLink>;
}

const PANEL_ID = "whole-period";
const LONGEST = PERIODS[PERIODS.length - 1];

const upper = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export function WholePeriod(props: WholePeriodProps) {
  const { days, category, kpi, shares, lastReading, now } = props;
  const [open, setOpen] = useState(false);
  const card = useRef<HTMLElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const line = kpi.data && lastReading !== undefined ? periodLine(kpi.data, { days, category }, lastReading, now) : null;
  const name = PERIODS.find((p) => p.days === days)?.label ?? "";

  const close = (e: React.KeyboardEvent) => {
    // the file's own panel and an open window close first
    if (e.key !== "Escape" || !open || e.currentTarget.querySelector("[data-export-panel]")) return;
    setOpen(false);
    button.current?.focus();
  };

  // what has just opened stands under the edge of the screen
  useEffect(() => {
    if (open) card.current?.scrollIntoView({ block: "nearest", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [open]);

  return (
    <section ref={card} data-whole-period={open ? "open" : "folded"} onKeyDown={close} className="scroll-my-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)]">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={PANEL_ID}
        onClick={() => setOpen((o) => !o)}
        className={`flex w-full cursor-pointer items-center gap-x-6 rounded-2xl px-5 py-4 text-left transition-colors hover:bg-[var(--surface-subtle)] ${open ? "rounded-b-none" : ""} ${FOCUS_INSIDE}`}
      >
        <span className="min-w-0 flex-1">
          {line ? (
            <span data-period-line className="block">
              {line.period && <span className="block text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{line.period}</span>}
              <span className={`block text-body text-[var(--text-secondary)] ${line.period ? "mt-0.5" : ""}`}>{upper(line.text)}</span>
            </span>
          ) : (
            <>
              <span className="block text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{name}</span>
              {!kpi.failed && <Skeleton className="mt-1.5 h-[13px] w-[min(520px,90%)]" />}
            </>
          )}
        </span>
        {!open && days === DEFAULT_DAYS && !category && shares.data && (
          <PeriodSpark values={trendRows(shares.data.points, "%").map((r) => r.value)} className="max-sm:hidden" />
        )}
        <ChevronDown aria-hidden="true" className={`h-4 w-4 shrink-0 text-[var(--text-muted)] transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`} strokeWidth={1.9} />
      </button>
      {kpi.failed && !kpi.data && (
        <div className="px-5 pb-4">
          <LoadFailed what="The numbers" onRetry={props.onRetry} busy={kpi.busy} />
        </div>
      )}
      <div id={PANEL_ID}>{open && <Panel {...props} />}</div>
    </section>
  );
}

function Panel({ api, days, onDays, category, onCategory, categories, kpi, shares, newest, newestStamp, stamp, onDay, lastReading, now, requestExport }: WholePeriodProps) {
  const [tab, setTab] = useState<PeriodTab>("osa");
  const usual = days === DEFAULT_DAYS && category === "";
  const asked = usual && tab === "osa";
  const other = useRead(asked ? null : `${tab}|${days}|${category}`, stamp, () => api.getTrends(tab, { days, category: category || undefined }));
  const trend = asked ? shares : other;
  const changes = usePeriodChanges(api, { open: true, days, category, stamp: usual ? newestStamp : stamp, first: usual ? newest : null });

  const slots = useMemo(() => stripSlots(days, now), [days, now]);
  const unit = tab === "osa" ? "%" : undefined;
  const values = useMemo(() => {
    if (!trend.data) return undefined;
    const rows = trendRows(trend.data.points, unit);
    const at = new Map(trend.data.points.map((p, i) => [p.t, rows[i].value]));
    return slots.map((s) => at.get(s.key) ?? null);
  }, [trend.data, slots, unit]);

  const figures = periodFigures(kpi.data ?? null, days, now);
  const chosen = figures.find((f) => f.tab === tab) ?? figures[0];
  const measured = measuredText(kpi.data ?? null, days);
  const loading = !kpi.data && !kpi.failed;
  const empty = nothingMeasured(kpi.data ?? null);
  const lined = values !== undefined && hasLine(values.map((value) => ({ value })), kpi.data ?? null);

  return (
    <div data-period-panel className="border-t border-[var(--border-subtle)] px-5 pb-5 pt-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Select
          size={32}
          label="Period"
          className="w-[150px] max-sm:w-auto max-sm:flex-[143_1_0px] max-[384px]:basis-full"
          value={String(days)}
          onChange={(v) => onDays(Number(v))}
          options={PERIODS.map((p) => ({ value: String(p.days), label: p.label }))}
        />
        <Select
          size={32}
          label="Category"
          className="w-[160px] max-sm:w-auto max-sm:flex-[153_1_0px] max-[384px]:basis-full"
          value={category}
          onChange={onCategory}
          options={[{ value: "", label: "All categories" }, ...categories.map((c) => ({ value: c, label: c }))]}
        />
      </div>

      {empty ? (
        <div data-period-empty className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-body text-[var(--text-secondary)]">
          <p>{emptyPeriodText(kpi.data ?? null, days, lastReading ?? null, now)}</p>
          {days < LONGEST.days && (
            <Button size={32} onClick={() => onDays(LONGEST.days)}>
              {`Show the ${LONGEST.label.toLowerCase()}`}
            </Button>
          )}
        </div>
      ) : (
        // where there is one column, which product ran out most comes first: it is what people open this for
        <div className="mt-4 grid gap-x-12 gap-y-6 xl:grid-cols-[minmax(0,6fr)_minmax(0,5fr)]">
          <div role="group" aria-label="Figures of the period: press one to see it day by day" className="grid grid-cols-2 gap-2 lg:grid-cols-4 xl:col-span-2">
            {figures.map((f) => {
              const on = tab === f.tab;
              return (
                <button
                  key={f.tab}
                  type="button"
                  aria-pressed={on}
                  data-kpi={f.tab}
                  data-kpi-value={loading ? undefined : f.value}
                  onClick={() => setTab(f.tab)}
                  className={`flex cursor-pointer flex-col items-start justify-start rounded-xl border px-3 py-2.5 text-left transition-colors ${FOCUS} ${
                    on ? "border-[var(--text-primary)] bg-[var(--surface-subtle)]" : "border-[var(--border-subtle)] hover:bg-[var(--surface-subtle)]"
                  }`}
                >
                  <span className="text-note text-[var(--text-secondary)]">{f.label}</span>
                  {loading ? <Skeleton className="mt-1.5 h-[28px] w-16" /> : <span className="text-number font-medium text-[var(--text-primary)]">{f.value}</span>}
                  {!loading && (f.unit || f.change) && (
                    <span data-figure-change className="text-note text-[var(--text-muted)]">
                      {[f.unit, f.change].filter(Boolean).join(" · ")}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          <div className="min-w-0">
            <Heading>
              {chosen.label}, {days === 1 ? "hour by hour" : "day by day"}
            </Heading>
            <p data-trend-explainer className="-mt-1.5 mb-3 text-note text-[var(--text-muted)]">
              {chosen.explain}
            </p>
            <div className="min-h-[300px] max-sm:min-h-[264px]">
              {trend.failed && !values ? (
                <LoadFailed what="The chart" onRetry={trend.reload} busy={trend.busy} />
              ) : !values || loading ? (
                <Skeleton className="h-[300px] w-full max-sm:h-[264px]" />
              ) : lined ? (
                <TrendChart key={tab} slots={slots} values={values} name={chosen.label} unit={unit} onOpen={(key) => onDay(days === 1 ? changeSlot(key, DEFAULT_DAYS) : key)} />
              ) : (
                <p className="text-body text-[var(--text-secondary)]">{emptyPeriodText(kpi.data ?? null, days, lastReading ?? null, now)}</p>
              )}
            </div>
          </div>
          <div className="min-w-0 max-xl:order-first">
            <Heading>Which product ran out most</Heading>
            <ProductTable changes={changes} days={days} figure={kpi.data?.period?.oos_started ?? null} />
          </div>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-[var(--border-subtle)] pt-4 text-body text-[var(--text-secondary)]">
        <p data-measured>{empty ? "" : measured}</p>
        <div className="flex items-center gap-3 max-sm:w-full max-sm:justify-between">
          Photo log, last 7 days
          <ExportCsvButton kind="capture-log" lastReading={lastReading} request={requestExport} />
        </div>
      </div>
    </div>
  );
}

const Heading = ({ children }: { children: React.ReactNode }) => <h3 className="mb-2 text-body font-medium text-[var(--text-primary)]">{children}</h3>;
