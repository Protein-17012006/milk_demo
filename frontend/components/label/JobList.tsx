// The fold "Choose a day" at the foot of the frames card: one line for each job, with its own button. Never an audit id.

import React, { useEffect, useRef, useState } from "react";
import { ChevronRight } from "lucide-react";
import type { ApiLabelJob } from "@/lib/api";
import { dueText, farText, framesText, jobTitle } from "@/lib/label-home";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";

const CHIP = "rounded-full px-2 py-0.5 text-note font-medium";

/** When a job closes, and the cans of it that match no known flavour; nothing for most jobs. */
export function JobChips({ job }: { job: Pick<ApiLabelJob, "due" | "far"> }) {
  const due = dueText(job.due);
  const far = farText(job.far);
  return (
    <>
      {due && <span data-due className={`${CHIP} bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]`}>{due}</span>}
      {far && <span data-far className={`${CHIP} bg-[var(--danger-bg)] text-[var(--danger-text)]`}>{far}</span>}
    </>
  );
}

interface JobListProps {
  jobs: ApiLabelJob[];
  /** The list is old (read again, or the read failed) or the studio is open: it starts nothing. */
  old: boolean;
  onStart(job: ApiLabelJob): void;
}

export function JobList({ jobs, old, onStart }: JobListProps) {
  const [open, setOpen] = useState(false);
  const list = useRef<HTMLUListElement>(null);
  // opened at the foot of the screen it would open out of sight
  useEffect(() => {
    if (open) list.current?.scrollIntoView({ block: "nearest" });
  }, [open]);
  return (
    <div className="border-t border-[var(--border-subtle)]">
      <button
        type="button"
        data-fold
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className={`flex min-h-11 w-full cursor-pointer items-center gap-2 px-5 text-left text-body font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
      >
        <ChevronRight aria-hidden="true" className={`h-4 w-4 shrink-0 text-[var(--text-secondary)] transition-transform ${open ? "rotate-90" : ""}`} />
        Choose a day
      </button>
      {open && (
        <ul ref={list} className="divide-y divide-[var(--border-subtle)] border-t border-[var(--border-subtle)]">
          {jobs.map((job) => (
            <li key={`${job.kind}-${job.day ?? ""}`} data-job={job.kind} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2 text-body">
              <span className="min-w-0 font-medium text-[var(--text-primary)] md:w-[18rem]">{jobTitle(job)}</span>
              <span className="tabular-nums text-[var(--text-secondary)]">{framesText(job.frames)}</span>
              <JobChips job={job} />
              {/* labelling needs a computer: a phone has the lines and no button */}
              <Button size={32} data-start="job" aria-disabled={old || undefined} onClick={() => onStart(job)} className="ml-auto max-md:hidden aria-disabled:cursor-not-allowed aria-disabled:opacity-50">
                {/* a set of questions has no day */}
                {job.kind === "run" || job.kind === "compare" ? "Only these" : "Only this day"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
