"use client";

// The live version, what it changed, the version before, the new one, and Put live, Discard, Roll back (3.6). It reads the
// page again while a request waits for the counting machine.

import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Card, focusHeading } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import type { ApiModelPage, ApiVersionRequest, VersionAction } from "@/lib/api-types";
import { liveTitle } from "@/lib/model-page";
import {
  askFor,
  beforeText,
  buttonsView,
  liveWords,
  pollDelay,
  quietText,
  requestError,
  requestStatus,
  requestUnseen,
  runnerQuiet,
  type Asking,
} from "@/lib/model-versions";
import { CandidateTable } from "./CandidateTable";

export interface VersionBlockProps {
  page: ApiModelPage;
  /** Only team_admin may act. */
  isAdmin: boolean;
  send: (body: Asking["body"]) => Promise<{ request: ApiVersionRequest }>;
  /** Reads the page again. */
  onSent: () => void;
}

export function VersionBlock({ page, isAdmin, send, onSent }: VersionBlockProps) {
  const { state, actions } = page.versions;
  const [asking, setAsking] = useState<Asking | null>(null);
  /** The live version of the page the last request was made from. */
  const [askedFrom, setAskedFrom] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  /** A request that was not answered with a yes (lib requestError), and how the page stood then. */
  const [error, setError] = useState<{ text: string; sure: boolean; stays: boolean; stamp: string } | null>(null);
  /** The request the server took last. */
  const [sent, setSent] = useState<ApiVersionRequest | null>(null);
  const card = useRef<HTMLElement>(null);
  /** The button the keyboard goes back to after Cancel. */
  const returnTo = useRef<VersionAction | null>(null);
  const reasonsId = useId();

  const request = requestStatus(state);
  const waiting = request.kind === "waiting" || requestUnseen(sent, state, page.now);
  const stamp = `${state.request?.id}|${state.last_result?.request_id}|${page.live_version}`;
  const readAt = new Date(page.now);
  const quiet = runnerQuiet(state.runner_seen_at, readAt.getTime());
  const silent = quietText(state, actions, waiting, readAt);
  const { buttons, reasons } = buttonsView(page, sending || waiting);
  const changed = liveWords(page);
  const before = beforeText(page);
  // a confirm step goes when its action is no longer allowed
  const ask = asking && !waiting && actions[asking.body.action] === null ? asking : null;
  // and does not come back when the action is allowed again
  if (asking && !ask) setAsking(null);
  // the error is said while the page stands as it did; a no also while another request runs, or it would look taken.
  // After that the page itself shows what came of it, and the line does not come back
  const told = error !== null && (error.stays || error.stamp === stamp || (error.sure && waiting));
  if (error && !told) setError(null);

  // while a request waits, look again: every few seconds for two minutes at most while the counting machine gives signs of
  // life, otherwise once a minute. A read that fails leaves the page as it was, so the next look is already set.
  const waitingSince = useRef<number | null>(null);
  useEffect(() => {
    if (!waiting) {
      waitingSince.current = null;
      return;
    }
    const at = Date.now();
    waitingSince.current ??= at;
    let timer: ReturnType<typeof setTimeout>;
    const look = (delay: number) => {
      timer = setTimeout(() => {
        onSent();
        look(60000);
      }, delay);
    };
    look(pollDelay({ waiting, quiet, waitedMs: at - waitingSince.current }));
    return () => clearTimeout(timer);
  }, [page, waiting, quiet, onSent]);

  const confirm = useCallback(async () => {
    if (!ask?.body.camera_id) return;
    setSending(true);
    setError(null);
    setAskedFrom(ask.live);
    try {
      setSent((await send(ask.body)).request ?? null);
    } catch (err) {
      setError({ ...requestError(err, ask.body.action), stamp });
    } finally {
      setSending(false);
      setAsking(null);
      const heading = card.current?.querySelector("h2");
      if (heading) focusHeading(heading);
      onSent();
    }
  }, [ask, stamp, send, onSent]);

  return (
    <Card ref={card} title={liveTitle(page.live_since)} data-model-versions>
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between lg:gap-6">
        <div className="min-w-0 space-y-1.5 text-body text-[var(--text-secondary)]">
          {changed.changed && <p className="text-[var(--text-primary)] [overflow-wrap:anywhere]">{changed.changed}</p>}
          {before && <p>{before}</p>}
          {changed.waiting && <p>{changed.waiting}</p>}
        </div>

        {isAdmin && !ask && (
          <div className="shrink-0 lg:max-w-[440px] lg:text-right">
            <div className="flex flex-wrap gap-2 lg:justify-end">
              {buttons.map((b) => (
                <Button
                  key={b.action}
                  kind={b.action === "put_live" ? "main" : "neutral"}
                  size={32}
                  data-model-action={b.action}
                  disabled={b.off}
                  aria-describedby={b.why ? reasonsId : undefined}
                  ref={(button) => {
                    if (button && returnTo.current === b.action) {
                      returnTo.current = null;
                      button.focus();
                    }
                  }}
                  onClick={() => {
                    setError(null);
                    setAsking(askFor(b.action, page, askedFrom));
                  }}
                >
                  {b.words}
                </Button>
              ))}
            </div>
            {reasons.length > 0 && (
              <ul id={reasonsId} className="mt-1.5 text-note text-[var(--text-muted)]">
                {reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>

      {ask && (
        <Notice
          tone="attention"
          data-version-confirm
          className="mt-3"
          action={
            <div className="flex gap-2">
              <Button size={32} busy={sending} onClick={confirm}>
                Confirm
              </Button>
              <Button
                kind="quiet"
                size={32}
                disabled={sending}
                // a second Enter must not send what the first one only asked about
                autoFocus
                onClick={() => {
                  returnTo.current = ask.body.action;
                  setAsking(null);
                }}
              >
                Cancel
              </Button>
            </div>
          }
        >
          {ask.question}
        </Notice>
      )}

      {silent && (
        <p data-runner-quiet className="mt-3 text-body text-[var(--danger-text)]">
          {silent}
        </p>
      )}
      {waiting && !quiet && (
        <p role="status" data-version-request="waiting" className="mt-3 text-body text-[var(--cta-soft-text)]">
          Waiting for the counting machine…
        </p>
      )}
      {request.kind === "failed" && (
        <p data-version-request="failed" className="mt-3 text-body text-[var(--danger-text)] [overflow-wrap:anywhere]">
          {request.message}
        </p>
      )}
      {error && told && (
        <p role="alert" className="mt-3 text-body text-[var(--danger-text)]">
          {error.text}
        </p>
      )}

      {page.candidate && (
        <div className="mt-4 border-t border-[var(--border-subtle)] pt-4">
          <CandidateTable candidate={page.candidate} names={page.sku_names} />
        </div>
      )}
    </Card>
  );
}
