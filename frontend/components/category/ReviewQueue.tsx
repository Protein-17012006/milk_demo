"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, X } from "lucide-react";
import type { ApiReviewQueueItem } from "@/lib/api";
import { isWaiting, orderForReview, reviewSummary } from "@/lib/review-queue";

const REASON: Record<string, string> = { "Low Confidence": "Low confidence", Unrecognized: "No SKU matched" };
const STATUS: Record<string, string> = { "Chờ duyệt": "Waiting", "Đã xác nhận": "Confirmed", "Đã sửa": "Corrected" };

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "2026-11-23T22:00:22+07:00" as "23/11 22:00", the time on the camera (UTC+7). */
const when = (ts?: string | null) =>
  ts && ts.length >= 16 ? `${ts.slice(8, 10)}/${ts.slice(5, 7)} ${ts.slice(11, 16)}` : "—";

interface ReviewBannerProps {
  items: ApiReviewQueueItem[];
  unrecognizedUnits: number | null;
  onOpen: () => void;
}

/** Above the product list: how many doubtful readings wait for a person, and what that person does with them. */
export function ReviewBanner({ items, unrecognizedUnits, onOpen }: ReviewBannerProps) {
  const s = reviewSummary(items);
  const unmatched =
    unrecognizedUnits && unrecognizedUnits > 0
      ? ` ${plural(unrecognizedUnits, "unit", "units")} on the shelf matched no SKU, so ${unrecognizedUnits === 1 ? "it is" : "they are"} not in the list below.`
      : "";

  if (s.waiting === 0) {
    return (
      <div
        data-review-banner="clear"
        className="flex flex-col gap-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
      >
        <div className="flex min-w-0 flex-1 items-start gap-[10px]">
          <CheckCircle2 className="mt-[2px] h-[16px] w-[16px] shrink-0 text-[var(--success-text)]" strokeWidth={1.9} />
          <p className="text-[13px] leading-[1.5] text-[var(--text-secondary)]">
            <span className="font-medium text-[var(--text-primary)]">Nothing to review.</span> When the model is unsure about a
            reading (confidence under 0.70, or no SKU matched), it waits in the review queue until a person confirms or
            corrects it.{unmatched}
          </p>
        </div>
        <button
          type="button"
          onClick={onOpen}
          className="inline-flex h-8 shrink-0 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer"
        >
          Open review queue
        </button>
      </div>
    );
  }

  const reasons = [
    s.waitingLowConfidence > 0 ? `${s.waitingLowConfidence} with confidence under 0.70` : "",
    s.waitingUnrecognized > 0 ? `${s.waitingUnrecognized} that matched no SKU` : "",
  ]
    .filter(Boolean)
    .join(" and ");
  return (
    <div
      data-review-banner="waiting"
      className="flex flex-col gap-3 rounded-2xl border border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
    >
      <div className="flex min-w-0 flex-1 items-start gap-[10px]">
        <AlertTriangle className="mt-[2px] h-[16px] w-[16px] shrink-0 text-[var(--cta-bg)]" strokeWidth={1.9} />
        <p className="text-[13px] leading-[1.5] text-[var(--cta-soft-text)]">
          <span className="font-semibold">{plural(s.waiting, "reading is", "readings are")} waiting for a check.</span>{" "}
          The model was unsure about {s.waiting === 1 ? "it" : "them"}
          {reasons ? `: ${reasons}` : ""}. Look at each frame, then confirm the AI&apos;s reading or correct it; both
          check the reading off.{unmatched}
        </p>
      </div>
      <button
        type="button"
        onClick={onOpen}
        className="inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] cursor-pointer"
      >
        Review readings
      </button>
    </div>
  );
}

interface ReviewQueueDialogProps {
  items: ApiReviewQueueItem[];
  onClose: () => void;
  onConfirm: (item: ApiReviewQueueItem) => void;
  /** Opens the Validation Card on this flagged reading; a correction saved there checks the item off. */
  onCorrect: (item: ApiReviewQueueItem) => void;
}

/** The review queue: readings still waiting for a person first, then the ones already checked. */
export function ReviewQueueDialog({ items, onClose, onConfirm, onCorrect }: ReviewQueueDialogProps) {
  const ordered = orderForReview(items);
  const waiting = ordered.filter((i) => isWaiting(i.status));
  const checked = ordered.filter((i) => !isWaiting(i.status));
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px] dark:bg-black/60"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="review-queue-title"
        className="w-full max-w-[680px] overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] shadow-[0_12px_36px_rgba(0,0,0,0.18)] dark:shadow-[0_16px_44px_rgba(0,0,0,0.55)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[var(--border-subtle)] px-5 py-4">
          <div>
            <h3 id="review-queue-title" className="text-[16px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">
              Review queue
            </h3>
            <p className="mt-1 max-w-[78ch] text-[12.5px] leading-[1.5] text-[var(--text-muted)]">
              Readings the model was unsure about: confidence under 0.70, or boxes that matched no SKU. Open the frame.
              If the reading is right, press Confirm AI. If it is wrong, press Correct: the card opens on that reading,
              and saving the correction checks it off. Each camera, SKU and reason keeps one item, and a new doubtful
              reading sets it back to waiting.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close review queue"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="max-h-[60vh] overflow-y-auto px-5 py-2">
          <QueueGroup title={`Waiting for a check (${waiting.length})`} empty="Nothing is waiting." items={waiting} onConfirm={onConfirm} onCorrect={onCorrect} />
          <QueueGroup title={`Checked (${checked.length})`} empty="Nothing has been checked yet." items={checked} />
        </div>
        <div className="flex justify-end border-t border-[var(--border-subtle)] px-5 py-3">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-4 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

function QueueGroup({
  title,
  empty,
  items,
  onConfirm,
  onCorrect,
}: {
  title: string;
  empty: string;
  items: ApiReviewQueueItem[];
  onConfirm?: (item: ApiReviewQueueItem) => void;
  onCorrect?: (item: ApiReviewQueueItem) => void;
}) {
  return (
    <section className="py-2">
      <h4 className="text-[12.5px] font-medium text-[var(--text-secondary)]">{title}</h4>
      {items.length === 0 ? (
        <p className="py-3 text-[12.5px] text-[var(--text-muted)]">{empty}</p>
      ) : (
        <ul className="divide-y divide-[var(--border-subtle)]">
          {items.map((det) => (
            <QueueItem key={det.queue_key} det={det} onConfirm={onConfirm} onCorrect={onCorrect} />
          ))}
        </ul>
      )}
    </section>
  );
}

function QueueItem({
  det,
  onConfirm,
  onCorrect,
}: {
  det: ApiReviewQueueItem;
  onConfirm?: (item: ApiReviewQueueItem) => void;
  onCorrect?: (item: ApiReviewQueueItem) => void;
}) {
  const waiting = isWaiting(det.status);
  return (
    <li
      data-queue-item
      data-queue-status={waiting ? "waiting" : "checked"}
      className="flex flex-wrap items-center justify-between gap-4 py-3"
    >
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-[var(--cta-soft-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--cta-soft-text)]">
            {REASON[det.flag_reason] ?? det.flag_reason}
          </span>
          <span className="rounded-full bg-[var(--surface-pill)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
            {STATUS[det.status] ?? det.status}
          </span>
        </div>
        <p className="mt-1 truncate text-[13px] font-medium text-[var(--text-primary)]">
          {det.sku_name || det.sku_id}: {plural(Number(det.unit_count), "unit", "units")} at confidence{" "}
          {Number(det.confidence_score).toFixed(2)}
        </p>
        <p className="mt-0.5 text-[11.5px] text-[var(--text-muted)]">
          {det.camera_id}, {when(det.capture_timestamp)}
          {!waiting && det.reviewed_by ? `. Checked by ${det.reviewed_by} on ${when(det.reviewed_at)}` : ""}
          {det.frame_presigned_url && (
            <>
              {". "}
              <a
                href={det.frame_presigned_url}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-[var(--cta-soft-text)] hover:underline"
              >
                Open frame
              </a>{" "}
              (link valid 15 min)
            </>
          )}
        </p>
      </div>
      {waiting && (onConfirm || onCorrect) && (
        <div className="flex shrink-0 items-center gap-2">
          {onConfirm && (
            <button
              type="button"
              title="The model read this right"
              onClick={() => onConfirm(det)}
              className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3 text-[12px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer"
            >
              Confirm AI
            </button>
          )}
          {onCorrect && (
            <button
              type="button"
              data-queue-correct
              title="The model read this wrong: open the card on this reading and save the right answer"
              onClick={() => onCorrect(det)}
              className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--cta-bg)]/30 bg-[var(--cta-soft-bg)] px-3 text-[12px] font-medium text-[var(--cta-soft-text)] transition-colors hover:bg-[var(--cta-bg)] hover:text-white cursor-pointer"
            >
              Correct
            </button>
          )}
        </div>
      )}
    </li>
  );
}
