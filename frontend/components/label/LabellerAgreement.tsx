"use client";

// For team admins, folded at the end of the Label page: how far each labeller agrees with the answer keys.

import React, { useLayoutEffect, useRef, useState } from "react";
import type { ApiLabellers } from "@/lib/api";
import { noKeyLeftText, pct, refusedText, stoppedText } from "@/lib/model-ui";
import { timeText } from "@/lib/time";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed, Notice } from "@/components/ui/Notice";
import { Fold } from "@/components/model/Fold";

interface LabellerAgreementProps {
  /** GET /model/labellers: the backend answers team admins only. */
  load: () => Promise<ApiLabellers>;
  /** PUT /model/audits/{id}/answer-key. */
  setKey: (auditId: string, on: boolean) => Promise<unknown>;
  /** Bumped by the page after a save in the labeller, so a new answer key or a new result shows. */
  reloadKey: number;
}

/**
 * How far each labeller's answers agree with the answer keys, by week, and the answer keys there are (operations-loop
 * design 5.4). After every nine frames a labeller saves, the next one in their queue is a check: a frame a team admin
 * labelled with care and marked. Labellers are not told which frames are checks, so nothing here links to one.
 */
export function LabellerAgreement({ load, setKey, reloadKey }: LabellerAgreementProps) {
  const [removed, setRemoved] = useState(0);
  const [removing, setRemoving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const now = useNow();
  const read = useRead("labellers", `${reloadKey}|${removed}`, load);
  const data = read.data;
  const root = useRef<HTMLDivElement>(null);
  /** The Remove button with the focus: its row goes once the key is off. */
  const focused = useRef<Element | null>(null);
  useLayoutEffect(() => {
    if (!focused.current || focused.current.isConnected) return;
    focused.current = null;
    if (document.activeElement && document.activeElement !== document.body) return;
    // the fold of the answer keys, or the card's own when no key is left
    const folds = root.current?.querySelectorAll<HTMLElement>("button[aria-expanded]");
    folds?.[folds.length - 1]?.focus({ preventScroll: true });
  });

  const remove = async (auditId: string) => {
    if (removing !== null) return;
    setRemoving(auditId);
    setError(null);
    try {
      await setKey(auditId, false);
      setRemoved((n) => n + 1);
    } catch (err) {
      setError(refusedText(err, "Not saved. Try again."));
    } finally {
      setRemoving(null);
    }
  };

  if (!data) {
    return read.failed ? <LoadFailed what="Labeller agreement" onRetry={read.reload} busy={read.busy} /> : null;
  }
  // with no key at all nothing has stopped: it has not begun
  const without = data.keys.length > 0 ? (data.without_key ?? []) : [];
  const when = (at?: string) => (at && at.length >= 16 ? timeText(at, now) : "—");

  return (
    <Card ref={root} data-labeller-agreement>
      <Fold title="Labeller agreement" note={stoppedText(without) && `: ${stoppedText(without)}`}>
        <div className="space-y-3 text-body text-[var(--text-secondary)]">
          <p className="max-w-[80ch]">
            Agreement with the answer keys on check frames. After every {(data.check_every ?? 10) - 1} frames a
            labeller saves, a check frame is put in their queue, as long as an answer key is left that they did not
            label, mark or get before. Labellers are not told which frames are checks. Only team admins see this.
          </p>
          {error && <Notice tone="problem">{error}</Notice>}
          {noKeyLeftText(without) && (
            <Notice tone="attention" data-no-key-left>
              {noKeyLeftText(without)}
            </Notice>
          )}
          {data.rows.length === 0 ? (
            <p data-no-agreement>
              {data.keys.length === 0
                ? "No answer keys yet. Label a frame with care, then tick 'Use as answer key'."
                : "No check frame has been answered yet."}
            </p>
          ) : (
            <table className="w-full text-left text-body text-[var(--text-primary)]">
              <thead className="border-b border-[var(--border-subtle)] text-note text-[var(--text-muted)]">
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
                  <tr key={`${r.labeller}|${r.week}`} data-agreement-row>
                    <td className="py-2 pr-3 [overflow-wrap:anywhere]">{r.labeller}</td>
                    <td className="py-2 pr-3">{r.week}</td>
                    <td className="py-2 pr-3 tabular-nums">{r.frames}</td>
                    <td className="py-2 pr-3 tabular-nums">
                      {r.agree} of {r.units}
                    </td>
                    <td className="py-2 font-semibold tabular-nums">{pct(r.agreement)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {data.keys.length > 0 && (
            <Fold title={`Answer keys (${data.keys.length})`}>
              <ul className="flex flex-col gap-1.5">
                {data.keys.map((k) => (
                  <li key={k.audit_id} data-answer-key-row className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span>
                      Frame of {when(k.capture_timestamp)}, marked by {k.answer_key_by ?? "—"} on {when(k.answer_key_at)} ·{" "}
                      {k.sheets_done} answered, {k.sheets_pending} waiting
                    </span>
                    {/* not `disabled`: a disabled button loses the keyboard's focus */}
                    <Button
                      size={32}
                      aria-disabled={removing !== null || undefined}
                      aria-busy={removing === k.audit_id || undefined}
                      className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
                      onFocus={(e) => (focused.current = e.currentTarget)}
                      onClick={() => void remove(k.audit_id)}
                    >
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            </Fold>
          )}
        </div>
      </Fold>
    </Card>
  );
}
