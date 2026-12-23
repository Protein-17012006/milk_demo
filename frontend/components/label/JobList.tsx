// The Label page's list of work: one box, one row per job, the older days behind a fold. Never an audit id.

import React, { Fragment, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { ApiLabelJob } from "@/lib/api";
import { dueText, farText, foldDays, foldText, jobCost, jobFacts, jobTitle, kindSentence } from "@/lib/label-home";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Kbd } from "./ProductPicker";

const CHIP = "rounded-full px-2 py-0.5 text-note font-medium";
// Name, facts and cost stand under each other, the button at their right from md. They are columns (the same widths in
// every row) only from xl: beside the open menu a narrower box leaves the facts no width.
const ROW = "flex flex-col gap-x-4 px-5 py-3 md:flex-row md:items-center";
const WORDS = "flex min-w-0 flex-1 flex-col gap-x-4 gap-y-0.5 xl:flex-row xl:items-center";
const NAME = "flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-body font-medium text-[var(--text-primary)] xl:w-[19rem]";
const FACTS = "min-w-0 text-body text-[var(--text-secondary)] xl:flex-1";
const COST = "text-body tabular-nums text-[var(--text-secondary)] xl:w-[17rem] xl:text-right";

interface JobListProps {
  jobs: ApiLabelJob[];
  training: boolean;
  /** The list is old (read again, or the read failed) or the studio is open: it is grey and starts nothing. */
  old: boolean;
  /** `chain`: the other rows follow by themselves (the first row's Start). */
  onStart(job: ApiLabelJob, chain: boolean): void;
}

export function JobList({ jobs, training, old, onStart }: JobListProps) {
  const [unfolded, setUnfolded] = useState(false);
  const { shown, folded } = foldDays(jobs);

  const row = (job: ApiLabelJob, before: ApiLabelJob | undefined) => {
    const first = job === jobs[0];
    const due = dueText(job.due);
    const far = farText(job.far);
    return (
      <Fragment key={`${job.kind}-${job.day ?? ""}`}>
        {job.kind !== before?.kind && (
          <p data-kind-sentence className="px-5 py-2.5 text-body text-[var(--text-secondary)]">
            {/* the width is the words', not the row's: the line under it runs across the box */}
            <span className="block max-w-[92ch]">{kindSentence(job.kind, training)}</span>
          </p>
        )}
        <div data-job={job.kind} className={ROW}>
          <div className={WORDS}>
            <div className={NAME}>
              {jobTitle(job)}
              {due && <span data-due className={`${CHIP} bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]`}>{due}</span>}
              {far && <span data-far className={`${CHIP} bg-[var(--danger-bg)] text-[var(--danger-text)]`}>{far}</span>}
            </div>
            <div data-facts className={FACTS}>
              {jobFacts(job)}
            </div>
            <div data-cost className={COST}>
              {jobCost(job)}
            </div>
          </div>
          {/* labelling needs a computer: a phone has the rows and no button */}
          <div className="flex justify-end max-md:hidden md:w-32 md:shrink-0">
            <Button kind={first ? "main" : "neutral"} size={32} data-start={first ? "all" : "job"} disabled={old} onClick={() => onStart(job, first)}>
              {first ? (
                <>
                  Start <Kbd light>Enter</Kbd>
                </>
              ) : job.kind === "run" || job.kind === "compare" ? (
                "Only these" // no day: a set of questions
              ) : (
                "Only this day"
              )}
            </Button>
          </div>
        </div>
      </Fragment>
    );
  };

  const Chevron = unfolded ? ChevronDown : ChevronRight;
  const sum = (of: (job: ApiLabelJob) => number) => folded.reduce((n, job) => n + of(job), 0);
  return (
    <Card flush data-jobs className={`overflow-hidden ${old ? "opacity-50" : ""}`} aria-busy={old || undefined}>
      <div className="divide-y divide-[var(--border-subtle)]">
        {shown.map((job, i) => row(job, shown[i - 1]))}
        {folded.length > 0 && (
          <button
            type="button"
            data-fold
            aria-expanded={unfolded}
            onClick={() => setUnfolded((v) => !v)}
            className={`${ROW} w-full cursor-pointer text-left hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
          >
            <span className={WORDS}>
              <span className={NAME}>
                <Chevron className="h-4 w-4 shrink-0" strokeWidth={1.9} />
                {foldText(folded)}
              </span>
              <span className={FACTS}>{jobFacts({ frames: sum((j) => j.frames), boxes: 0, kept: 0, closed: 0 })}</span>
              <span className={COST}>
                {jobCost({ asks: sum((j) => j.asks), about: folded.some((j) => j.about), minutes: sum((j) => j.minutes) })}
              </span>
            </span>
            <span className="max-md:hidden md:w-32 md:shrink-0" />
          </button>
        )}
        {unfolded && folded.map((job, i) => row(job, i ? folded[i - 1] : shown[shown.length - 1]))}
      </div>
    </Card>
  );
}
