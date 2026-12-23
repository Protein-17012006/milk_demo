"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { createApiClient, type ApiLabelHome } from "@/lib/api";
import { ASKS_EVERY_BOX, HOW_IT_WORKS, didText, headText, mayStart, nextJob, pageEnterStarts, trainingOn } from "@/lib/label-home";
import { Card } from "@/components/ui/Card";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { JobList } from "./JobList";
import { LabelStudio } from "./LabelStudio";

const H2 = "text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]";
const WORDS = "max-w-[92ch] text-body text-[var(--text-secondary)]";
/** Narrower than this there is no studio: no button (CSS md:) and no Enter. */
const NARROW = "(max-width: 767px)";

/**
 * The Label page (/label): the frames of one camera that wait, most useful job first, what the person's answers did, and
 * how it works; Start opens the label studio on a job's frames (spec 2026-12-23-website-tidy-design, 4.5). The first
 * row's Start (and Enter) runs the jobs one after another: when the studio closes after a job's last frame, the list is
 * read again and the next job with a frame not yet opened starts. Another row's button runs only that job.
 */
export function LabelHome() {
  const { isLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const allowed = isApproved && hasGroup("team_admin", "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [cameraId, setCameraId] = useState<string | undefined>(undefined);
  const [home, setHome] = useState<ApiLabelHome | null>(null);
  const [now, setNow] = useState<Date | null>(null); // when the list was read
  const [error, setError] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  // the worklist asked for, and the one last read (or failed): between the two the shown list is old and starts nothing
  const want = `${cameraId ?? ""}|${reloadKey}`;
  const [readKey, setReadKey] = useState<string | null>(null);
  const reading = readKey !== want;
  // the studio's frames; run counts the opened lists, so each one mounts a fresh studio
  const [open, setOpen] = useState<{ ids: string[]; chain: boolean; run: number } | null>(null);
  const opened = useRef(new Set<string>()); // frames opened in this run of jobs
  const chainNext = useRef(false); // the next worklist read opens the next job

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    const key = `${cameraId ?? ""}|${reloadKey}`;
    api
      .getLabelHome(cameraId)
      .then((res) => {
        if (cancelled) return;
        setReadKey(key);
        setHome(res);
        setNow(new Date());
        setError(false);
        if (chainNext.current) {
          chainNext.current = false;
          const ids = nextJob(res.jobs, opened.current);
          if (ids) {
            ids.forEach((id) => opened.current.add(id));
            setOpen((prev) => ({ ids, chain: true, run: (prev?.run ?? 0) + 1 }));
          }
        }
      })
      .catch(() => {
        if (cancelled) return;
        chainNext.current = false;
        setReadKey(key);
        setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, api, cameraId, reloadKey]);

  /** Opens the studio on a job; nothing while one is open (a key reaching the page behind it), the list is old, or the
   * screen is narrow (lib mayStart). */
  const start = (ids: string[], chain: boolean) => {
    if (ids.length === 0 || !mayStart({ reading, failed: error, open: !!open, narrow: window.matchMedia(NARROW).matches })) return;
    opened.current = new Set(ids);
    setOpen((prev) => ({ ids, chain, run: (prev?.run ?? 0) + 1 }));
  };

  /** The studio closed: after the last frame of a chained run the next job opens once the worklist is read again. */
  const closeStudio = (finished: boolean) => {
    chainNext.current = finished && !!open?.chain;
    setOpen(null);
    setReloadKey((k) => k + 1);
  };

  // Enter on the page starts the first job (lib pageEnterStarts: not while a control of the page has the focus, except
  // the menu link of this page); start() has the other conditions
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "Enter" || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
    const target = e.target as HTMLElement | null;
    const control = target?.closest?.("button, a, input, select, textarea, [contenteditable='true']") ?? null;
    const path = control instanceof HTMLAnchorElement ? new URL(control.href, window.location.href).pathname : null;
    if (!pageEnterStarts(control && { tag: control.tagName.toLowerCase(), path }, window.location.pathname)) return;
    const first = home?.jobs[0];
    if (!first) return;
    e.preventDefault();
    start(first.audit_ids, true);
  };
  const onKeyRef = useRef(onKey);
  useEffect(() => {
    onKeyRef.current = onKey;
  });
  useEffect(() => {
    const listener = (e: KeyboardEvent) => onKeyRef.current(e);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  if (isLoading) return <div className="min-h-full bg-[var(--canvas-bg)]" aria-busy="true" />;
  if (!allowed) {
    return (
      <Page title="Label">
        <p data-label-denied className="text-body text-[var(--text-secondary)]">
          The Label page is for the team that labels the shelf frames; log in with a team account to use it.
        </p>
      </Page>
    );
  }

  const jobs = home?.jobs ?? [];
  return (
    // inert while the studio is open: nothing behind it takes the focus or a key (the studio itself is a portal)
    <div inert={open ? true : undefined} className="min-h-full bg-[var(--canvas-bg)]">
      <Page
        title="Label"
        line={
          home &&
          now && (
            <p data-lead className="text-body text-[var(--text-secondary)]">
              {headText(jobs, now)}
            </p>
          )
        }
        action={
          home && home.cameras.length > 1 ? (
            <Select
              label="Camera"
              value={home.camera_id ?? ""}
              onChange={setCameraId}
              options={home.cameras.map((c) => ({ value: c, label: c }))}
            />
          ) : undefined
        }
      >
        {error && <LoadFailed what="The list of frames" busy={reading} onRetry={() => setReloadKey((k) => k + 1)} />}
        {!home && !error && (
          <Card flush data-jobs-loading aria-busy="true">
            <div className="divide-y divide-[var(--border-subtle)]">
              {[0, 1, 2].map((i) => (
                <div key={i} className="px-5 py-4">
                  <Skeleton className="h-4 w-full max-w-[28rem]" />
                </div>
              ))}
            </div>
          </Card>
        )}
        {home && (
          <>
            {jobs.length > 0 && (
              <div className="space-y-2">
                <JobList
                  key={home.camera_id ?? ""}
                  jobs={jobs}
                  training={trainingOn(home.did)}
                  old={reading || error || !!open}
                  onStart={(job, chain) => start(job.audit_ids, chain)}
                />
                <p className="text-note text-[var(--text-muted)] max-md:hidden">
                  Start goes down these rows by itself. Close it any time: saved frames stay saved.
                </p>
                <p data-needs-computer className="text-note text-[var(--text-muted)] md:hidden">
                  Labelling needs a computer screen.
                </p>
              </div>
            )}

            <section className="space-y-1">
              <h2 className={H2}>What your answers did</h2>
              {didText(home.did).map((line, i) => (
                <p key={line} data-tile={i === 0 ? "answers" : home.did.clean_new !== null ? "run" : "checks"} className={WORDS}>
                  <ModelLink text={line} />
                </p>
              ))}
            </section>

            <section className="space-y-1">
              <h2 className={H2}>How it works</h2>
              <div data-how className={WORDS}>
                {(home.keeping ? HOW_IT_WORKS : ASKS_EVERY_BOX).map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </div>
            </section>
          </>
        )}
      </Page>

      {open && (
        <LabelStudio
          key={open.run}
          auditIds={open.ids}
          onClose={closeStudio}
          onChanged={() => undefined} // the list is read again when the studio closes
          isAdmin={hasGroup("team_admin")}
        />
      )}
    </div>
  );
}

/** A sentence in which "Model" is a link to the Model page. */
function ModelLink({ text }: { text: string }) {
  const [before, after] = text.split(" on Model");
  if (after === undefined) return <>{text}</>;
  return (
    <>
      {before} on{" "}
      <Link href="/model/" className="underline underline-offset-2 hover:text-[var(--text-primary)]">
        Model
      </Link>
      {after}
    </>
  );
}
