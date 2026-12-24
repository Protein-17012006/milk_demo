"use client";

// "Accuracy": how much was labelled, the three numbers, each product, and the two folds under them.

import React from "react";
import { Loader2 } from "lucide-react";
import type { ApiModelSummary } from "@/lib/api-types";
import { headlines, sampleText, enoughSamples, type Headline } from "@/lib/accuracy";
import { OUT_OF_SCOPE_LIMIT, keptText, pct } from "@/lib/model-ui";
import { count } from "@/lib/format";
import type { Read } from "@/lib/use-read";
import { Button, LinkButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { ByDay } from "./ByDay";
import { KpiTable } from "./KpiTable";
import { ProductsTable } from "./ProductsTable";

interface AccuracyProps {
  summary: Read<ApiModelSummary>;
  choice: string;
  options: { value: string; label: string }[];
  onChoice: (choice: string) => void;
  onRelabel: () => void;
  finding: boolean;
  relabelFailed: boolean;
}

const TONE: Record<Headline["tone"], string> = {
  met: "text-[var(--success-text)]",
  missed: "text-[var(--danger-text)]",
  none: "text-[var(--text-primary)]",
};

/** The Relabel button goes with the last old-rule frame. When it holds the keyboard then, the choice of frames beside
 * it takes it over. */
function handOnFocus(button: HTMLButtonElement | null) {
  return () => {
    if (document.activeElement === button) document.querySelector<HTMLElement>("[data-focus-back]")?.focus();
  };
}

function Numbers({ summary }: { summary: ApiModelSummary }) {
  return (
    <ul className="grid gap-3 sm:grid-cols-3">
      {headlines(summary).map((h) => (
        <li key={h.key} data-headline={h.key} data-tone={h.tone} className="rounded-xl border border-[var(--border-subtle)] px-4 py-3">
          <p className="text-body text-[var(--text-secondary)]">{h.title}</p>
          {/* a count is too few to judge, so it is grey like the dash */}
          <p className={`mt-1 text-number font-semibold tracking-[-0.02em] tabular-nums ${h.value.endsWith("%") ? TONE[h.tone] : "text-[var(--text-muted)]"}`}>
            {h.value}
          </p>
          {h.detail && <p className="mt-0.5 text-note text-[var(--text-muted)]">{h.detail}</p>}
        </li>
      ))}
    </ul>
  );
}

export function Accuracy({ summary, choice, options, onChoice, onRelabel, finding, relabelFailed }: AccuracyProps) {
  const data = summary.data;
  const recent = choice === "14";
  const sentence = data ? sampleText(data.n_audits, data.by_day.length, choice) : null;
  // the menu cuts a long version id off, and ids differ at their end
  const version = ["live", "14", "all"].includes(choice) ? null : options.find((o) => o.value === choice)?.label;
  const kept = data ? keptText(data.kept) : null;
  const outside = data?.out_of_scope_share;
  const manyUnjudged =
    data &&
    outside &&
    (outside.value ?? 0) > OUT_OF_SCOPE_LIMIT &&
    enoughSamples({ frames: data.n_audits, days: data.by_day.length, true_units: outside.n });

  return (
    <Card
      title="Accuracy"
      action={
        <div className="flex items-center gap-2 text-body text-[var(--text-secondary)]">
          <span aria-hidden="true">Frames from</span>
          <Select data-focus-back label="Frames from" className="w-[190px]" value={choice} onChange={onChoice} options={options} />
        </div>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div className="min-w-0 text-body text-[var(--text-secondary)]">
            {sentence ? <p data-sample>{sentence}</p> : !summary.failed && <Skeleton className="h-[18px] w-[280px] max-w-full" />}
            {version && (
              <p data-chosen-version className="font-mono [overflow-wrap:anywhere]">
                {version}
              </p>
            )}
            {kept && <p data-kept-answers>{kept}</p>}
            {data && choice === "all" && data.old_rule_frames > 0 && (
              <div data-old-rule-frames className="flex flex-wrap items-center gap-2">
                <p>{`${count(data.old_rule_frames, "frame")} ${data.old_rule_frames === 1 ? "was" : "were"} labelled before rule B.`}</p>
                {/* the label studio needs a wide screen, as on the Label page */}
                {/* aria-disabled while the frames are looked for, as Start: a disabled button loses the focus, and the label
                    studio gives it back to where it was */}
                <Button
                  ref={handOnFocus}
                  kind="quiet"
                  size={32}
                  data-relabel-old-frames
                  aria-disabled={finding || undefined}
                  aria-busy={finding || undefined}
                  onClick={() => {
                    if (!finding) onRelabel();
                  }}
                  className="max-md:hidden aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
                >
                  {finding && <Loader2 aria-hidden="true" className="h-4 w-4 animate-spin" />}
                  Relabel
                </Button>
                <p data-needs-computer className="text-note text-[var(--text-muted)] md:hidden">
                  Labelling needs a computer screen.
                </p>
              </div>
            )}
            {relabelFailed && <p className="text-[var(--danger-text)]">The frames to relabel could not be loaded.</p>}
          </div>
          <LinkButton href="/label" size={32} data-label-frames>
            Label frames
          </LinkButton>
        </div>

        {summary.failed && !data && <LoadFailed what="The labelled frames" onRetry={summary.reload} busy={summary.busy} />}
        {!data && !summary.failed && (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-[96px]" />
              ))}
            </div>
            <Skeleton className="h-[160px]" />
          </>
        )}
        {data && (
          <>
            <Numbers summary={data} />
            {manyUnjudged && (
              <p data-out-of-scope-share className="text-body text-[var(--text-secondary)]">
                {pct(outside!.value)} of the boxes could not be judged (almost hidden, on a lower tier, or the flavour
                is unclear) and are left out of every number.
              </p>
            )}
            {data.n_audits > 0 && <ProductsTable summary={data} reliability={recent} />}
            <div className="divide-y divide-[var(--border-subtle)] border-t border-[var(--border-subtle)]">
              <KpiTable summary={data} />
              {data.n_audits > 0 && <ByDay summary={data} />}
            </div>
          </>
        )}
      </div>
    </Card>
  );
}
