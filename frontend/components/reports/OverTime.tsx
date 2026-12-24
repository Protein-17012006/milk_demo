"use client";

// "Over time": the period and category on show, its four figures one under the other, and beside them the day book of the
// one that is open.

import React from "react";
import type { ApiKpiResponse } from "@/lib/api";
import type { Slot } from "@/lib/day-strip";
import { emptyPeriodText, hasLine, measuredText, PERIODS, periodFigures, type PeriodTab } from "@/lib/over-time";
import type { Read } from "@/lib/use-read";
import { Button, FOCUS } from "@/components/ui/Button";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { FLAT, SQUARE } from "./ShelfParts";
import { TrendChart } from "./TrendChart";

interface OverTimeProps {
  days: number;
  onDays: (days: number) => void;
  /** "" for every category. */
  category: string;
  onCategory: (category: string) => void;
  categories: string[];
  tab: PeriodTab;
  onTab: (tab: PeriodTab) => void;
  kpi: Read<ApiKpiResponse>;
  trend: Pick<Read<unknown>, "failed" | "busy" | "reload">;
  slots: Slot[];
  /** The open figure at each place, null where nobody measured; undefined until it is known. */
  values: (number | null)[] | undefined;
  /** The place that is chosen; null for none. */
  picked: Slot | null;
  onPick: (key: string | null) => void;
  /** The places where the product that is pointed at changed. */
  marked: Set<string>;
  /** Brings What changed into sight, where it is not beside the day book. */
  onShow: () => void;
  /** The period has no reading at all, and What changed has said so. */
  brief: boolean;
  /** The time of the shelf's last reading, ISO in UTC+7. */
  lastReading: string | null;
  now: Date;
}

const LONGEST = PERIODS[PERIODS.length - 1];

export function OverTime(props: OverTimeProps) {
  const { days, onDays, category, onCategory, categories, tab, onTab, kpi, trend, slots, values, picked, onPick, marked, onShow, brief, lastReading, now } = props;
  const figures = periodFigures(kpi.data ?? null, days);
  const open = figures.find((f) => f.tab === tab) ?? figures[0];
  const measured = measuredText(kpi.data ?? null, days);
  const loading = !kpi.data && !kpi.failed;
  const unit = tab === "osa" ? "%" : undefined;
  const lined = values !== undefined && hasLine(values.map((value) => ({ value })), kpi.data ?? null);
  // nobody measured in this period: four dashes and an empty frame say less than one sentence
  const empty = brief || (kpi.data !== undefined && values !== undefined && !lined && figures.every((f) => f.unit === "" && !/\d/.test(f.value)));

  const nothingRead = kpi.failed && !kpi.data && trend.failed && !values;

  return (
    <section>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2.5">
        <h2 className="mr-1 text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">Over time</h2>
        {/* a phone: the two boxes take a line of their own, under the title and how much was measured */}
        <div className="flex gap-3 max-sm:order-1 max-sm:basis-full [&_select]:rounded-[3px]! [&_select:focus-visible]:outline-2! [&_select:focus-visible]:outline-solid! [&_select:focus-visible]:outline-offset-2! [&_select:focus-visible]:outline-[var(--focus)]! md:[&_select]:h-8!">
          <Select
            label="Period"
            className="w-[150px] max-sm:w-auto max-sm:flex-1"
            value={String(days)}
            onChange={(v) => onDays(Number(v))}
            options={PERIODS.map((p) => ({ value: String(p.days), label: p.label }))}
          />
          <Select
            label="Category"
            className="w-[160px] max-sm:w-auto max-sm:flex-1"
            value={category}
            onChange={onCategory}
            options={[{ value: "", label: "All categories" }, ...categories.map((c) => ({ value: c, label: c }))]}
          />
        </div>
        {measured && (
          <p data-measured className="ml-auto text-body text-[var(--text-secondary)]">
            {measured}
          </p>
        )}
      </div>

      {kpi.failed && !kpi.data && <LoadFailed what="The numbers" onRetry={kpi.reload} busy={kpi.busy} className={`mt-3 ${FLAT}`} />}
      {empty ? (
        <div data-period-empty className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-body text-[var(--text-secondary)]">
          {/* the sentence of What changed is right above this one when the period is out of reach of the last reading */}
          <p>{brief ? "There is nothing to draw for these days." : emptyPeriodText(kpi.data ?? null, days, lastReading, now)}</p>
          {brief && days < LONGEST.days && (
            <Button size={32} onClick={() => onDays(LONGEST.days)} className={SQUARE}>
              {`Show the ${LONGEST.label.toLowerCase()}`}
            </Button>
          )}
        </div>
      ) : (
        <div className={`mt-3 grid gap-x-10 gap-y-5 xl:mt-2 ${nothingRead ? "" : "xl:grid-cols-[512px_minmax(0,1fr)]"}`}>
          {/* with neither the numbers nor the line, four dashes to choose from lead nowhere */}
          <div role="group" aria-label="Figures of the period" hidden={nothingRead} className="self-start">
            {figures.map((f) => {
              const on = tab === f.tab;
              return (
                <button
                  key={f.tab}
                  type="button"
                  aria-pressed={on}
                  data-kpi={f.tab}
                  data-kpi-value={loading ? undefined : f.value}
                  onClick={() => onTab(f.tab)}
                  // the open figure has a bright edge towards its line, and is the only one that explains itself on a phone
                  className={`grid w-full cursor-pointer grid-cols-[68px_minmax(0,1fr)] items-start gap-x-3 border-l-[3px] py-[3px] pl-3 text-left max-xl:py-1.5 ${FOCUS} ${
                    on ? "border-[var(--text-primary)]" : "border-[var(--steel)] hover:border-[var(--field)]"
                  }`}
                >
                  {loading ? <Skeleton className="my-1 h-5 w-14" /> : <span className="text-number font-semibold text-[var(--text-primary)]">{f.value}</span>}
                  <span className="min-w-0 pt-0.5">
                    <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span className={`text-body leading-[1.3] ${on ? "font-semibold text-[var(--text-primary)]" : "text-[var(--text-primary)]"}`}>{f.label}</span>
                      {!loading && (f.unit || f.change) && (
                        <span data-figure-change className="text-note leading-[1.3] text-[var(--text-primary)]">{[f.unit, f.change].filter(Boolean).join(" · ")}</span>
                      )}
                    </span>
                    <span data-trend-explainer={on || undefined} className={`block text-note leading-[1.3] text-[var(--text-secondary)] ${on ? "" : "max-xl:hidden"}`}>
                      {f.explain}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>

          <div className="min-h-[190px] min-w-0">
            {trend.failed && !values ? (
              <LoadFailed what="The chart" onRetry={trend.reload} busy={trend.busy} className={FLAT} />
            ) : !values || loading ? (
              // the numbers say whether anything was counted: no line of zeros before they are in
              <Skeleton className="h-[190px] w-full rounded-none!" />
            ) : lined ? (
              <>
                <TrendChart slots={slots} values={values} name={open.label} unit={unit} picked={picked?.key ?? null} onPick={onPick} marked={marked} />
                {picked && (
                  // under each other, the list of the chosen day is out of sight
                  <Button size={32} data-show-changes onClick={onShow} className={`mt-3 xl:hidden ${SQUARE}`}>
                    See what changed {picked.span}
                  </Button>
                )}
              </>
            ) : (
              <p className="py-3 text-body text-[var(--text-secondary)]">{emptyPeriodText(kpi.data ?? null, days, lastReading, now)}</p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
