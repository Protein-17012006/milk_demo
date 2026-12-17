"use client";

import React, { useEffect, useState } from "react";
import type { ApiLabellers } from "@/lib/api";
import { noKeyLeftText, pct } from "@/lib/model-ui";

interface LabellerAgreementProps {
  /** GET /model/labellers: the backend answers team admins only. */
  load: () => Promise<ApiLabellers>;
  /** PUT /model/audits/{id}/answer-key. */
  setKey: (auditId: string, on: boolean) => Promise<unknown>;
  /** Bumped by the page after a save in the labeller, so a new answer key or a new result shows. */
  reloadKey: number;
}

/** "2026-11-28T09:04:28+07:00" as "28/11 09:04", the time on the camera (UTC+7). */
const when = (ts?: string) => (ts && ts.length >= 16 ? `${ts.slice(8, 10)}/${ts.slice(5, 7)} ${ts.slice(11, 16)}` : "—");

/**
 * For team admins: how far each labeller's answers agree with the answer keys, by week, and the answer keys there
 * are (operations-loop design 5.4). After every nine frames a labeller saves, the next one in their queue is a
 * check: a frame a team admin labelled with care and marked. Labellers are not told which frames are checks, so
 * nothing on this page links to one.
 */
export function LabellerAgreement({ load, setKey, reloadKey }: LabellerAgreementProps) {
  const [data, setData] = useState<ApiLabellers | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    load()
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [load, reloadKey, tick]);

  const remove = async (auditId: string) => {
    setRemoving(auditId);
    try {
      await setKey(auditId, false);
      setTick((n) => n + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRemoving(null);
    }
  };

  if (!data && !error) return null;

  return (
    <section
      data-labeller-agreement
      className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-5 text-[13px] text-[var(--text-primary)]"
    >
      <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">Labeller agreement</h2>
      <p className="mt-1 text-[12.5px] leading-[1.5] text-[var(--text-secondary)]">
        Agreement with the answer keys on check frames. After every {(data?.check_every ?? 10) - 1} frames a labeller
        saves, a check frame is put in their queue, as long as an answer key is left that they did not label, mark
        or get before. Labellers are not told which frames are checks. Only team admins see this block.
      </p>
      {error && (
        <p className="mt-3 rounded-xl bg-[var(--danger-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--danger-text)]">
          {error}
        </p>
      )}
      {data && data.keys.length > 0 && noKeyLeftText(data.without_key ?? []) && (
        <p
          data-no-key-left
          role="status"
          className="mt-3 rounded-xl border border-[var(--cta-bg)]/25 bg-[var(--cta-soft-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--cta-soft-text)]"
        >
          {noKeyLeftText(data.without_key ?? [])}
        </p>
      )}

      {data && data.rows.length === 0 && (
        <p data-no-agreement className="mt-3 text-[12.5px] text-[var(--text-secondary)]">
          {data.keys.length === 0
            ? "No answer keys yet. Label a frame with care, then tick 'Use as answer key'."
            : "No check frame has been answered yet."}
        </p>
      )}

      {data && data.rows.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[420px] text-left text-[12.5px] text-[var(--text-primary)]">
            <thead className="border-b border-[var(--border-subtle)] text-[11.5px] text-[var(--text-muted)]">
              <tr>
                <th className="py-2 pr-3 font-medium">Labeller</th>
                <th className="py-2 pr-3 font-medium">Week</th>
                <th className="py-2 pr-3 font-medium">Check frames</th>
                <th className="py-2 pr-3 font-medium">Units that agree</th>
                <th className="py-2 font-medium">Agreement</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {data.rows.map((r) => (
                <tr key={`${r.labeller}|${r.week}`} data-agreement-row className="transition-colors hover:bg-[var(--surface-subtle)]">
                  <td className="py-2 pr-3">{r.labeller}</td>
                  <td className="py-2 pr-3 text-[var(--text-secondary)]">{r.week}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.frames}</td>
                  <td className="py-2 pr-3 tabular-nums text-[var(--text-secondary)]">
                    {r.agree} of {r.units}
                  </td>
                  <td className="py-2 font-semibold tabular-nums">{pct(r.agreement)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && data.keys.length > 0 && (
        <details className="mt-4 text-[12.5px] text-[var(--text-secondary)]">
          <summary className="cursor-pointer select-none font-medium text-[var(--text-primary)]">
            Answer keys ({data.keys.length})
          </summary>
          <ul className="mt-2 flex flex-col gap-1.5">
            {data.keys.map((k) => (
              <li key={k.audit_id} data-answer-key-row className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span>
                  Frame of {when(k.capture_timestamp)}, marked by {k.answer_key_by ?? "—"} on {when(k.answer_key_at)} ·{" "}
                  {k.sheets_done} answered, {k.sheets_pending} waiting
                </span>
                <button
                  type="button"
                  disabled={removing !== null}
                  onClick={() => void remove(k.audit_id)}
                  className="inline-flex h-7 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-2.5 text-[11.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] disabled:opacity-40 cursor-pointer"
                >
                  {removing === k.audit_id ? "Removing…" : "Remove"}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
