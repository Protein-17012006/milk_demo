"use client";

import React, { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useAuth } from "@/lib/auth";
import { createApiClient, type ApiLabelHome } from "@/lib/api";
import { jobRun, mayStart, pageEnterStarts, topCard } from "@/lib/label-home";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { Card, focusHeading } from "@/components/ui/Card";
import { Select } from "@/components/ui/Field";
import { Page } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { AlertsCard } from "./AlertsCard";
import { FramesCard, type NextPhoto } from "./FramesCard";
import { LabelStudio } from "./LabelStudio";
import { TeamAdmin } from "./TeamAdmin";
import { useAlerts } from "./useAlerts";

/** Narrower than this there is no studio: no button (CSS md:), no Enter and no photo of the next frame. */
const NARROW = "(max-width: 767px)";
/** The link to a photo lives 15 minutes; an older one is not shown. */
const PHOTO_FRESH_MS = 10 * 60_000;

function watchNarrow(changed: () => void) {
  const query = window.matchMedia(NARROW);
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
}

/**
 * The Label page (/label): the team's two pieces of work (spec 2026-12-25-label-team-desk-design, 3). The frames of one
 * camera that wait, most useful job first, with Start into the label studio; and the question whether the alerts are
 * right, answered in a window. Work that waits stands on top and has the orange button. Start (and Enter) runs the jobs one
 * after another: when the studio closes after a job's last frame, the list is read again and the next job with a frame not
 * yet opened starts; opening the window of the alerts meanwhile ends the run. A day chosen by its own button runs only
 * that day. A team admin has, under the two, "Relabel" and Labeller agreement (TeamAdmin).
 */
export function LabelHome() {
  const { isLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const allowed = isApproved && hasGroup("team_admin", "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [cameraId, setCameraId] = useState<string | undefined>(undefined);
  const [home, setHome] = useState<ApiLabelHome | null>(null);
  const [error, setError] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  // the worklist asked for, and the one last read (or failed): between the two the shown list is old and starts nothing
  const want = `${cameraId ?? ""}|${reloadKey}`;
  const [readKey, setReadKey] = useState<string | null>(null);
  const reading = readKey !== want;
  // the studio's frames; run counts the opened lists, so each one mounts a fresh studio
  const [open, setOpen] = useState<{ ids: string[]; chain: boolean; run: number; relabel?: boolean } | null>(null);
  const [run] = useState(jobRun); // which frames this run of jobs opened, and whether the next read opens the next job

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
        setError(false);
        const ids = run.next(res.jobs);
        if (ids) setOpen((prev) => ({ ids, chain: true, run: (prev?.run ?? 0) + 1 }));
      })
      .catch(() => {
        if (cancelled) return;
        run.stop();
        setReadKey(key);
        setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, api, cameraId, reloadKey, run]);

  const now = useNow();
  const waits = (home?.jobs.length ?? 0) > 0;
  // the alerts are read after the list, and the product list they need after that: the account runs few Lambdas at once
  const alerts = useAlerts({ api, wanted: allowed && (home !== null || error), pictured: home !== null && !waits, now });
  const [shown, setShown] = useState(false);
  const top = topCard({ frames: home?.jobs.length ?? null, listFailed: error, alertsKnown: alerts.goal !== null || alerts.failed, shown });
  if (top !== null && !shown) setShown(true);

  // At once when the window of the alerts opens (a layout effect: before a list on its way can arrive): the run ends
  useLayoutEffect(() => {
    if (alerts.open) run.stop();
  }, [alerts.open, run]);

  // The photo of the frame that opens first, read after the alerts; only where the studio can be, and not under it.
  const narrow = useSyncExternalStore(watchNarrow, () => window.matchMedia(NARROW).matches, () => true);
  const nextId = home?.jobs[0]?.audit_ids[0];
  const turn = alerts.goal !== null || alerts.failed;
  const next = useRead(allowed && !narrow && !open && turn && nextId ? nextId : null, "", () =>
    // of the boxes only where they are: the photo is cut to the shelf, and nothing is drawn on it
    api.getStudioFrame(nextId as string).then((f) => ({ url: f.frame_url, shelf: f.ai_boxes.map((b) => b.box) }))
  );
  let photo: NextPhoto = next.data?.url && next.at ? { url: next.data.url, shelf: next.data.shelf, at: next.at } : undefined;
  if (narrow || next.failed || next.data?.url === null || (next.at && now.getTime() - next.at > PHOTO_FRESH_MS)) photo = null;

  // After the studio: the button that opened it may go with the list read again (a day labelled to its end is listed no
  // more). With the list read and nothing holding the keyboard, Start takes it; without Start, the heading on top.
  const closed = useRef(false);
  useEffect(() => {
    if (!closed.current || reading || open) return;
    closed.current = false;
    if (document.activeElement !== document.body) return;
    const button = document.querySelector<HTMLElement>('[data-start="all"]');
    const heading = document.querySelector<HTMLElement>("[data-frames-card] h2, [data-alerts-card] h2");
    if (button) button.focus();
    else if (heading) focusHeading(heading);
  }, [reading, open]);

  /** Opens the studio on a job; nothing while one is open or the window of the alerts is (a key reaching the page behind
   * it), the list is old, or the screen is narrow (lib mayStart). */
  const start = (ids: string[], chain: boolean) => {
    if (ids.length === 0 || !mayStart({ reading, failed: error, open: !!open, alerts: alerts.open, narrow: window.matchMedia(NARROW).matches })) return;
    run.start(ids);
    setOpen((prev) => ({ ids, chain, run: (prev?.run ?? 0) + 1 }));
  };

  /** Opens the studio on finished frames to label them again. It is called when their list has arrived, so what the
   * page looks like then decides: the ref holds the last drawn one. */
  const relabel = (ids: string[]) => {
    if (ids.length === 0) return;
    if (!mayStart({ reading, failed: false, open: !!open, alerts: alerts.open, narrow: window.matchMedia(NARROW).matches })) return;
    run.stop();
    setOpen((prev) => ({ ids, chain: false, relabel: true, run: (prev?.run ?? 0) + 1 }));
  };
  const relabelRef = useRef(relabel);
  useEffect(() => {
    relabelRef.current = relabel;
  });

  /** The studio closed: after the last frame of a chained run the next job opens once the worklist is read again. */
  const closeStudio = (finished: boolean) => {
    run.closed(finished && !!open?.chain);
    closed.current = true;
    setOpen(null);
    setReloadKey((k) => k + 1);
  };

  // Enter on the page starts the first job (lib pageEnterStarts: not while a control of the page has the focus, except
  // the menu link of this page); start() has the other conditions. A heading or a row that was given the focus (the
  // alerts card after its window, the answer keys after a Remove) keeps Enter too.
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "Enter" || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
    const target = e.target as HTMLElement | null;
    const control = target?.closest?.("button, a, input, select, textarea, h2[tabindex], li[tabindex], [contenteditable='true']") ?? null;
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

  const cards = [
    <FramesCard
      key="frames"
      home={home}
      failed={error}
      busy={reading}
      old={reading || error || !!open}
      onRetry={() => setReloadKey((k) => k + 1)}
      photo={photo}
      onStart={(job, chain) => start(job.audit_ids, chain)}
    />,
    <AlertsCard key="alerts" alerts={alerts} onTop={top === "alerts"} now={now} />,
  ];
  return (
    <>
      {/* inert while the studio is open: nothing behind it takes the focus or a key (the studio itself is a portal) */}
      <div inert={open ? true : undefined} className="min-h-full bg-[var(--canvas-bg)]">
        <Page
          title="Label"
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
          {top === null ? (
            <Card data-label-loading aria-busy="true">
              <span className="sr-only">Loading</span>
              <div className="space-y-2">
                <Skeleton className="h-5 w-40" />
                <Skeleton className="h-4 w-full max-w-[28rem]" />
                <Skeleton className="h-9 w-32 rounded-full" />
              </div>
            </Card>
          ) : top === "frames" ? (
            cards
          ) : (
            [cards[1], cards[0]]
          )}
          {/* after both cards: it is not work that waits, and has no orange */}
          {hasGroup("team_admin") && top !== null && (alerts.goal !== null || alerts.failed) && (
            <TeamAdmin api={api} reloadKey={reloadKey} waiting={reading || !!open} onRelabel={(ids) => relabelRef.current(ids)} />
          )}
        </Page>
      </div>

      {alerts.window}
      {open && (
        <LabelStudio
          key={open.run}
          auditIds={open.ids}
          relabel={open.relabel}
          onClose={closeStudio}
          onChanged={() => undefined} // the list is read again when the studio closes
          isAdmin={hasGroup("team_admin")}
        />
      )}
    </>
  );
}
