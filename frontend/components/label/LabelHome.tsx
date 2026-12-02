"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "@/lib/auth";
import { createApiClient, type ApiLabelHome, type ApiLabelJob } from "@/lib/api";
import {
  HOW_IT_WORKS,
  NOT_KEEPING,
  WHAT_IT_DOES,
  dayLabel,
  didTiles,
  dueText,
  farText,
  jobCost,
  jobFacts,
  jobTitle,
  leadText,
  nextJob,
  pageEnterStarts,
  vietnamDay,
} from "@/lib/label-home";
import { LabelStudio } from "./LabelStudio";
import { Kbd } from "./ProductPicker";

const errText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const H2 = "mb-2.5 mt-[30px] text-[13px] font-semibold uppercase tracking-[0.6px] text-[#6B7280]";
const CHIP = "ml-2.5 inline-block rounded-full px-[9px] py-0.5 align-[2px] text-[12px] font-semibold";

/** One job of the worklist: its number, title and chips, facts, what it does, cost and Start. Never an audit id. */
function JobCard({ job, n, today, ready, onStart }: { job: ApiLabelJob; n: number; today: string; ready: boolean; onStart(): void }) {
  const first = n === 1;
  const facts = jobFacts(job);
  const cost = jobCost(job);
  const due = dueText(job.due);
  const far = farText(job.far);
  return (
    <div
      data-job={job.kind}
      className={`mb-2.5 grid grid-cols-[44px_1fr_auto] items-start gap-x-4 gap-y-1 rounded-[14px] border bg-white px-[18px] py-4 ${
        first ? "border-[#EE730A] shadow-[0_0_0_1px_#EE730A]" : "border-[#E5E7EB]"
      }`}
    >
      <div
        className={`row-span-3 flex h-9 w-9 items-center justify-center rounded-full text-[16px] font-bold ${
          first ? "bg-[#EE730A] text-white" : "bg-[#F3F4F6]"
        }`}
      >
        {n}
      </div>
      <div className="col-start-2 text-[16px] font-bold">
        {jobTitle(job, today)}
        {due && <span data-due className={`${CHIP} bg-[#FEF3C7] text-[#92400E]`}>{due}</span>}
        {far && <span data-far className={`${CHIP} bg-[#FEE2E2] text-[#991B1B]`}>{far}</span>}
      </div>
      <div data-facts className="col-start-2 text-[#374151]">
        <b className="text-[#111827]">{facts.lead}</b>
        {facts.rest.map((part) => ` · ${part}`).join("")}
      </div>
      <div className="col-start-2 text-[13px] text-[#6B7280]">
        <b className="font-semibold text-[#374151]">What it does:</b> {WHAT_IT_DOES[job.kind]}
      </div>
      <div className="col-start-3 row-span-3 row-start-1 flex flex-col items-end gap-1.5">
        <div data-cost className="whitespace-nowrap text-[15px] font-bold">
          {cost.answers}
          <small className="block text-right text-[12px] font-medium text-[#6B7280]">{cost.time}</small>
        </div>
        <button
          type="button"
          data-start={first ? "all" : "job"}
          disabled={!ready} // while the worklist is read again this card may already be done
          onClick={onStart}
          className={`cursor-pointer rounded-[9px] px-[22px] py-2 text-[14px] font-bold disabled:cursor-wait disabled:opacity-60 ${
            first ? "bg-[#EE730A] text-white" : "border border-[#D1D5DB] bg-white text-[#111827] hover:bg-[#F9FAFB]"
          }`}
        >
          Start
          {first && (
            <span className="ml-2">
              <Kbd light>Enter</Kbd>
            </span>
          )}
        </button>
      </div>
    </div>
  );
}

/**
 * The Label page (/label): today's work of one camera, most useful job first, what the person's answers did, and how
 * it works; Start opens the label studio on a job's frames (spec 2026-12-02-label-studio-design, 5.6). The first
 * job's Start (and Enter) runs the jobs one after another: when the studio closes after a job's last frame, the
 * worklist is read again and the next job with a frame not yet opened starts. A job's own Start runs only that job.
 */
export function LabelHome() {
  const { isLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const allowed = isApproved && hasGroup("team_admin", "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [cameraId, setCameraId] = useState<string | undefined>(undefined);
  const [home, setHome] = useState<ApiLabelHome | null>(null);
  const [today, setToday] = useState("");
  const [error, setError] = useState<string | null>(null);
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
        setToday(vietnamDay(new Date()));
        setError(null);
        if (chainNext.current) {
          chainNext.current = false;
          const ids = nextJob(res.jobs, opened.current);
          if (ids) {
            ids.forEach((id) => opened.current.add(id));
            setOpen((prev) => ({ ids, chain: true, run: (prev?.run ?? 0) + 1 }));
          }
        }
      })
      .catch((err) => {
        if (cancelled) return;
        chainNext.current = false;
        setReadKey(key);
        setError(errText(err));
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, api, cameraId, reloadKey]);

  /** Opens the studio on a job; nothing while one is open (a key reaching the page behind it) or the list is old. */
  const start = (ids: string[], chain: boolean) => {
    if (ids.length === 0 || open || reading) return;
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
  // the menu link of this page); never while the studio is open or the worklist is being read
  const onKey = (e: KeyboardEvent) => {
    if (open || reading || e.key !== "Enter" || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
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

  if (isLoading) return <div className="min-h-full bg-[#F6F7F9]" aria-busy="true" />;
  if (!allowed) {
    return (
      <div className="mx-auto w-full px-4 pt-6 pb-8 sm:px-6 lg:px-7">
        <h1 className="border-b border-black/10 pb-[18px] text-[22px] font-normal text-black">Label</h1>
        <p data-label-denied className="mt-6 text-[14px] text-[#6B7280]">
          The Label page is for the team that labels the shelf frames; sign in with a team account to use it.
        </p>
      </div>
    );
  }

  const jobs = home?.jobs ?? [];
  const lead = leadText(jobs);
  return (
    // inert while the studio is open: nothing behind it takes the focus or a key (the studio itself is a portal)
    <div inert={open ? true : undefined} className="min-h-full bg-[#F6F7F9] text-[14px] text-[#111827]">
      <div data-label-top className="flex items-center gap-[18px] bg-[#111827] px-5 py-2.5 text-white">
        <b className="text-[15px]">Label studio</b>
        {today && <span className="text-[#C9CED6]">{dayLabel(today)}</span>}
        {home && home.cameras.length > 1 && (
          <select
            aria-label="Camera"
            value={home.camera_id ?? ""}
            onChange={(e) => setCameraId(e.target.value)}
            className="ml-auto cursor-pointer rounded-[7px] border border-white/25 bg-[#111827] px-2.5 py-1 text-white"
          >
            {home.cameras.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="mx-auto max-w-[920px] px-5 pb-[60px] pt-[26px]">
        <h1 className="text-[24px] font-bold">Today&apos;s work</h1>
        {error && (
          <div data-label-error className="mt-3 flex flex-wrap items-center gap-3 rounded-[8px] bg-[#FEF2F2] px-3 py-2 text-[13px] text-[#991B1B]">
            <span>Could not read the worklist: {error}</span>
            <button type="button" onClick={() => setReloadKey((k) => k + 1)}
              className="cursor-pointer rounded-[8px] border border-[#FCA5A5] bg-white px-3 py-1 font-semibold hover:bg-[#FEE2E2]">
              Try again
            </button>
          </div>
        )}
        {!home && !error && <p className="mb-5 mt-1 text-[#6B7280]">Loading…</p>}

        {home && (
          <>
            <p data-lead className="mb-5 mt-1 text-[#6B7280]">
              {lead.before}
              {lead.strong && <b className="text-[#111827]">{lead.strong}</b>}
              {lead.after}
            </p>
            {jobs.map((job, i) => (
              <JobCard
                key={`${job.kind}-${job.day ?? ""}`}
                job={job}
                n={i + 1}
                today={today}
                ready={!reading && !open}
                onStart={() => start(job.audit_ids, i === 0)}
              />
            ))}

            <h2 className={H2}>What your answers did · last {home.did.days} days</h2>
            <div className="grid grid-cols-3 gap-2.5">
              {didTiles(home.did).map((tile) => (
                <div key={tile.key} data-tile={tile.key} className="rounded-[14px] border border-[#E5E7EB] bg-white px-4 py-3.5">
                  <b className="block text-[24px] leading-[1.15]">{tile.big}</b>
                  <span className="mt-[3px] block text-[12.5px] leading-[1.35] text-[#6B7280]">{tile.text}</span>
                  {tile.bar !== undefined && (
                    <div className="mt-2 h-1.5 overflow-hidden rounded-[3px] bg-[#F3F4F6]">
                      <i className="block h-full bg-[#EE730A]" style={{ width: `${Math.round(tile.bar * 100)}%` }} />
                    </div>
                  )}
                </div>
              ))}
            </div>

            <h2 className={H2}>How it works</h2>
            {home.keeping ? (
              <ol data-how className="m-0 list-decimal rounded-[14px] border border-[#E5E7EB] bg-white py-3.5 pl-[34px] pr-[18px] leading-[1.7] text-[#374151]">
                {HOW_IT_WORKS.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ol>
            ) : (
              <p data-how className="rounded-[14px] border border-[#E5E7EB] bg-white px-[18px] py-3.5 leading-[1.7] text-[#374151]">
                {NOT_KEEPING}
              </p>
            )}
          </>
        )}
      </div>

      {open && (
        <LabelStudio
          key={open.run}
          auditIds={open.ids}
          onClose={closeStudio}
          onChanged={() => undefined} // the worklist is read again when the studio closes
          isAdmin={hasGroup("team_admin")}
        />
      )}
    </div>
  );
}
