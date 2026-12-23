"use client";

// The live model version of each camera and, folded, what can be done about it: the candidate that runs in parallel,
// how people's answers compare the two, the requests of a team admin and the history.

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronRight } from "lucide-react";
import type { ApiCameraVersions, ApiModelVersions, VersionAction } from "@/lib/api";
import {
  candidateText,
  canPutLive,
  keptChoice,
  madeText,
  noPhotoNote,
  pollDelay,
  requestStatus,
  runLine,
  runnerQuiet,
  sinceText,
  skuRows,
  statusText,
  verdictText,
  versionLabelsText,
  type Choice,
} from "@/lib/model-versions";
import type { Read } from "@/lib/use-read";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed, Notice } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";

interface ModelVersionsProps {
  /** GET /model/versions, read by the page: it also says which version the accuracy is about. */
  read: Read<ApiModelVersions>;
  send: (body: { camera_id: string; action: VersionAction; version_id?: string }) => Promise<unknown>;
  isAdmin: boolean;
  /** Product names for model labels. */
  names: Record<string, string>;
  /** The newest photo of any store, ISO in UTC+7. */
  lastPhoto: string | null;
  now: Date;
}

interface Asking {
  cameraId: string;
  action: VersionAction;
  versionId?: string;
  question: string;
}

const RESTART_NOTE = "The counting worker restarts; counting pauses for about a minute.";
const VERDICT_TONE: Record<string, string> = {
  better: "text-[var(--success-text)]",
  worse: "text-[var(--danger-text)]",
  no_difference: "text-[var(--text-primary)]",
  waiting: "text-[var(--text-muted)]",
};
const ID = "font-mono text-body [overflow-wrap:anywhere] text-[var(--text-primary)]";

export function ModelVersions({ read, send, isAdmin, names, lastPhoto, now }: ModelVersionsProps) {
  const cameras = read.data?.cameras;
  const [error, setError] = useState<string | null>(null);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [sending, setSending] = useState(false);
  const { reload, busy: reading, failed } = read;

  // while a request waits for a counting machine that gives signs of life, look again every few seconds, for
  // two minutes at most; otherwise once a minute
  const waiting = (cameras ?? []).some((c) => requestStatus(c.state).kind === "waiting");
  const waitingSince = useRef<number | null>(null);
  useEffect(() => {
    if (reading) return; // the next wait starts when this read has answered
    const at = Date.now();
    if (!waiting) waitingSince.current = null;
    else if (waitingSince.current === null) waitingSince.current = at;
    const quiet = (cameras ?? []).every((c) => runnerQuiet(c.state.runner_seen_at, at));
    const delay = pollDelay({ waiting, quiet, waitedMs: waitingSince.current === null ? 0 : at - waitingSince.current });
    const timer = setTimeout(reload, delay);
    return () => clearTimeout(timer);
  }, [waiting, cameras, reading, failed, reload]);

  const confirm = useCallback(async () => {
    if (!asking) return;
    setSending(true);
    setError(null);
    try {
      await send({ camera_id: asking.cameraId, action: asking.action, version_id: asking.versionId });
    } catch (err) {
      setError(err instanceof Error ? err.message : "The request could not be sent.");
    } finally {
      setSending(false);
      setAsking(null);
      reload();
    }
  }, [asking, send, reload]);

  if (!cameras) {
    return failed ? (
      <LoadFailed what="The model versions" onRetry={reload} busy={reading} />
    ) : (
      <Skeleton className="h-[72px] w-full" />
    );
  }

  return (
    <>
      {cameras.map((camera) => (
        <Camera
          key={camera.camera_id}
          camera={camera}
          title={cameras.length > 1 ? `Live version · ${camera.camera_id}` : "Live version"}
          isAdmin={isAdmin}
          names={names}
          note={noPhotoNote(lastPhoto, now)}
          now={now}
          readAt={read.at ?? now.getTime()}
          asking={asking?.cameraId === camera.camera_id ? asking : null}
          sending={sending}
          error={error}
          ask={setAsking}
          confirm={confirm}
        />
      ))}
    </>
  );
}

interface CameraProps {
  camera: ApiCameraVersions;
  title: string;
  isAdmin: boolean;
  names: Record<string, string>;
  note: string | null;
  now: Date;
  /** When the data on show was read: a website that cannot read says nothing about the counting machine. */
  readAt: number;
  asking: Asking | null;
  sending: boolean;
  error: string | null;
  ask: (asking: Asking | null) => void;
  confirm: () => void;
}

function Camera({ camera, title, isAdmin, names, note, now, readAt, asking, sending, error, ask, confirm }: CameraProps) {
  const { state, candidate, versions } = camera;
  const [choice, setChoice] = useState<Choice | null>(null);
  const request = requestStatus(state);
  const busy = sending || request.kind === "waiting";
  const quiet = runnerQuiet(state.runner_seen_at, readAt);
  // open by itself when something in it needs a person
  const situation = [candidate?.version, state.request?.id, request.kind, quiet, error !== null].join("|");
  const kept = keptChoice(choice, situation);
  if (kept !== choice) setChoice(kept);
  const open = kept?.open ?? (Boolean(candidate) || request.kind !== "idle" || quiet || error !== null);
  // a confirm step must not vanish because what had opened the block has passed
  const askHere = (next: Asking) => {
    setChoice({ open: true, situation });
    ask(next);
  };
  const rows = candidate ? skuRows(candidate.tally.per_sku, names) : [];
  const made = madeText(versions.find((v) => v.version_id === state.live)?.created_at);
  const line = [made, candidateText(candidate), state.training?.enabled === false && "training is off"]
    .filter(Boolean)
    .join(", ");

  return (
    <Card data-model-versions={camera.camera_id}>
      <div className="text-body text-[var(--text-secondary)]">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <div className="min-w-0">
            <p data-version-live className="flex flex-wrap items-baseline gap-x-2">
              <span className="text-title font-medium text-[var(--text-primary)]">{title}</span>
              <span className={ID}>{state.live ?? "—"}</span>
            </p>
            <p data-version-candidate={candidate ? undefined : "none"} className="mt-0.5">
              {line.charAt(0).toUpperCase() + line.slice(1)}
            </p>
          </div>
          <Button kind="quiet" size={32} aria-expanded={open} onClick={() => setChoice({ open: !open, situation })} className="-ml-3">
            <ChevronRight
              aria-hidden="true"
              className={`h-4 w-4 transition-transform ${open ? "rotate-90" : ""}`}
              strokeWidth={1.9}
            />
            {isAdmin ? "History and roll back" : "History"}
          </Button>
        </div>

        {open && (
          <div className="mt-3 space-y-3 border-t border-[var(--border-subtle)] pt-3">
            {candidate && (
              <div data-version-candidate>
                <p>
                  <span className="font-medium text-[var(--text-primary)]">Candidate:</span>{" "}
                  <span className={ID}>{candidate.version}</span> ·{" "}
                  {statusText(candidate.status, versions.find((v) => v.version_id === candidate.version)?.stopped_reason)} ·{" "}
                  {runLine(candidate.tally)}
                </p>
                <p data-version-verdict={candidate.verdict.state} className={`mt-1 font-medium ${VERDICT_TONE[candidate.verdict.state] ?? ""}`}>
                  {verdictText(candidate.verdict, names)}
                </p>
                {rows.length > 0 && (
                  <table className="mt-3 w-full max-w-[560px] text-left text-body text-[var(--text-primary)]">
                    <thead className="border-b border-[var(--border-subtle)] text-note text-[var(--text-muted)]">
                      <tr>
                        <th className="py-1.5 pr-3 font-medium">Product</th>
                        <th className="py-1.5 pr-3 text-right font-medium">Units judged</th>
                        <th className="py-1.5 pr-3 text-right font-medium">Live right</th>
                        <th className="py-1.5 text-right font-medium">Candidate right</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {rows.map((r) => (
                        <tr key={r.key}>
                          <td className="py-1.5 pr-3">{r.name}</td>
                          <td className="py-1.5 pr-3 text-right tabular-nums">{r.units}</td>
                          <td className="py-1.5 pr-3 text-right tabular-nums">{r.liveRight}</td>
                          <td className="py-1.5 text-right tabular-nums">{r.candRight}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {quiet && (
              <p data-runner-quiet className="text-[var(--danger-text)]">
                The counting machine has not answered since {sinceText(state.runner_seen_at, now)}. A request waits
                until it is back, and is dropped if that takes more than 30 minutes.
              </p>
            )}
            {request.kind === "waiting" && !quiet && (
              <p data-version-request="waiting" className="text-[var(--cta-soft-text)]">
                Waiting for the counting machine…
              </p>
            )}
            {request.kind === "failed" && (
              <p data-version-request="failed" className="text-[var(--danger-text)]">
                {request.message}
              </p>
            )}
            {error && <p className="text-[var(--danger-text)]">{error}</p>}

            {isAdmin && !asking && (
              <div className="flex flex-wrap gap-2">
                {candidate && (
                  <>
                    <Button
                      kind="main"
                      data-put-live
                      disabled={!canPutLive(candidate.verdict, isAdmin, busy)}
                      onClick={() =>
                        askHere({
                          cameraId: camera.camera_id,
                          action: "put_live",
                          versionId: candidate.version,
                          question: `Put ${candidate.version} live? ${RESTART_NOTE}`,
                        })
                      }
                    >
                      Put live
                    </Button>
                    <Button
                      data-discard
                      disabled={busy}
                      onClick={() =>
                        askHere({
                          cameraId: camera.camera_id,
                          action: "discard",
                          versionId: candidate.version,
                          question: `Discard ${candidate.version}? It stops running in parallel; the live version is not touched.`,
                        })
                      }
                    >
                      Discard
                    </Button>
                  </>
                )}
                {state.previous && (
                  <Button
                    data-roll-back
                    disabled={busy}
                    className="max-w-full !whitespace-normal [overflow-wrap:anywhere]"
                    onClick={() =>
                      askHere({
                        cameraId: camera.camera_id,
                        action: "rollback",
                        question: `Roll back to ${state.previous}? ${RESTART_NOTE}`,
                      })
                    }
                  >
                    Roll back to {state.previous}
                  </Button>
                )}
              </div>
            )}
            {asking && (
              <Notice
                tone="attention"
                data-version-confirm
                action={
                  <div className="flex gap-2">
                    <Button size={32} busy={sending} onClick={confirm}>
                      Confirm
                    </Button>
                    <Button kind="quiet" size={32} disabled={sending} onClick={() => ask(null)}>
                      Cancel
                    </Button>
                  </div>
                }
              >
                <p className="[overflow-wrap:anywhere]">{asking.question}</p>
                {note && <p>{note}</p>}
              </Notice>
            )}

            {versions.length > 0 && (
              <ul className="flex flex-col gap-1">
                {versions.map((v) => (
                  <li key={v.version_id}>
                    <span className={ID}>{v.version_id}</span> · {statusText(v.status, v.stopped_reason)}
                    {madeText(v.created_at) && ` · ${madeText(v.created_at)}`} ·{" "}
                    <span data-version-labels>{versionLabelsText(v)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
