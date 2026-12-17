"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, Check, ShieldCheck, X, ZoomIn } from "lucide-react";
import {
  MILK_FLAG_THRESHOLD,
  MISMATCH_TYPE_OPTIONS,
  auditStatusText,
  lastSeenNote,
  type SkuProduct,
} from "@/lib/products-ui";
import { notInViewNote } from "@/lib/shelf-now";
import { focusRegion } from "@/lib/frame-geometry";
import { correctionButton, correctionChanged } from "@/lib/review-queue";
import { FrameViewer } from "./FrameViewer";
import { Skeleton } from "@/components/ui/Skeleton";

interface ProductDetailsModalProps {
  product: SkuProduct | null;
  /** The account may save corrections (field_team, team_admin); others see the reading without the form. */
  canReview: boolean;
  onClose: () => void;
  /** Saves the correction; resolves to whether the backend took it. The card says "Saved" only then. */
  onSaveAudit?: (
    productId: string,
    payload: { expectedLabel: string; mismatchType: string }
  ) => Promise<boolean>;
  /** A card opened from the review queue: accepts the reading as it is; resolves to whether it was confirmed. */
  onConfirm?: () => Promise<boolean>;
  /** Reloads GET /products/{sku} into the card; resolves to the reading id it now shows. */
  onRefreshDetail?: () => Promise<string | null>;
}

/** "2026-11-26T15:45:23+07:00" as "15:45 on 26/11", the time on the camera (UTC+7). */
const when = (ts: string) => (ts.length >= 16 ? `${ts.slice(11, 16)} on ${ts.slice(8, 10)}/${ts.slice(5, 7)}` : "—");

const ROW = "grid grid-cols-1 gap-1 sm:grid-cols-[200px_1fr]";
const PILL = "rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-2.5";

/**
 * One reading of one product. The frame with the reading's boxes comes first: it is the plainest answer to "can
 * this count be trusted". The team also gets the correction form; the fields of the CV Output row and the capture
 * (boxes as numbers, keys, ids) sit folded under "Technical details".
 */
export function ProductDetailsModal({
  product,
  canReview,
  onClose,
  onSaveAudit,
  onConfirm,
  onRefreshDetail,
}: ProductDetailsModalProps) {
  const [expectedLabel, setExpectedLabel] = useState(
    () => product?.audit.expectedLabel ?? ""
  );
  const [mismatchType, setMismatchType] = useState(
    () => product?.audit.mismatchType ?? "None"
  );
  const [savedNotice, setSavedNotice] = useState(false);
  // a save or a confirm is on its way: both buttons wait for the answer
  const [saving, setSaving] = useState(false);
  // Frame viewer: null = closed. One link refresh per opening, then a plain error.
  const [viewer, setViewer] = useState<{ notice: string | null; retried: boolean } | null>(null);
  // The frame in the card: its real size (the zoom needs it), or that it did not load.
  const [frame, setFrame] = useState<{ url: string; w: number; h: number } | { url: string; failed: true } | null>(null);
  const frameUrl = product?.cvOutput.frame_url ?? null;

  useEffect(() => {
    function handleEsc(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    if (product) {
      document.addEventListener("keydown", handleEsc);
    }
    return () => document.removeEventListener("keydown", handleEsc);
  }, [product, onClose]);

  useEffect(() => {
    if (!frameUrl) return;
    let alive = true;
    const img = new window.Image();
    img.onload = () => {
      if (alive) setFrame({ url: frameUrl, w: img.naturalWidth, h: img.naturalHeight });
    };
    img.onerror = () => {
      if (alive) setFrame({ url: frameUrl, failed: true });
    };
    img.src = frameUrl;
    return () => {
      alive = false;
      img.onload = null;
      img.onerror = null;
    };
  }, [frameUrl]);

  if (!product) return null;

  const { cvOutput, audit } = product;
  const boxes = cvOutput.bounding_box;
  const frameAvailable = Boolean(cvOutput.frame_url) && boxes.length > 0;
  const frameReason =
    product.detailFetchedAt === null ? "Loading the frame…" : "No frame stored for this reading";
  // the frame state of the link on show (a reloaded reading brings a new link)
  const shown = frame && frame.url === frameUrl ? frame : null;
  const loaded = shown && !("failed" in shown) ? shown : null;
  // the frame is still on its way (the reading's link, then the image itself): a skeleton holds its place
  const frameLoading = frameAvailable ? !shown : product.detailFetchedAt === null;
  const region = loaded ? focusRegion(boxes, loaded.w, loaded.h) : null;
  const labelSize = region ? region.w / 45 : 0;

  const openViewer = async () => {
    if (!frameAvailable) return;
    // Signed links live 15 minutes: reload the reading first when the card is older than 10.
    if (onRefreshDetail && Date.now() - (product.detailFetchedAt ?? 0) > 600_000) {
      await onRefreshDetail();
    }
    setViewer({ notice: null, retried: false });
  };

  const handleFrameError = async () => {
    if (!viewer) return;
    if (viewer.retried || !onRefreshDetail) {
      setViewer({ ...viewer, notice: "Frame could not be loaded." });
      return;
    }
    const before = cvOutput.reading_id;
    setViewer({ notice: null, retried: true });
    const now = await onRefreshDetail();
    // A failed reload keeps the dead link: say so plainly instead of claiming a reload.
    setViewer((v) =>
      v && {
        ...v,
        notice:
          now === null
            ? "Frame could not be loaded."
            : "The signed link expired, so the card reloaded the latest reading." +
              (now !== before ? ` It is now ${now}.` : ""),
      }
    );
  };
  const confidencePct = Math.round(cvOutput.confidence_score * 100);
  const auditStatus = auditStatusText(product.status, audit.reviewedAt);
  const lastSeen = product.notInView
    ? product.notInViewInfo
      ? notInViewNote(product.notInViewInfo.since, boxes.length, cvOutput.capture_timestamp, new Date())
      : "Not in view."
    : lastSeenNote(cvOutput.unit_count, boxes.length, cvOutput.capture_timestamp);

  // Save Correction saves a change only; a reading left as it is gets confirmed instead (operations-loop design 5.4)
  const changed = correctionChanged(product.id, expectedLabel, mismatchType);
  const saveButton = correctionButton(changed, saving, savedNotice);

  const handleSave = async () => {
    if (saveButton.disabled || !onSaveAudit) return;
    setSaving(true);
    const saved = await onSaveAudit(product.id, { expectedLabel, mismatchType });
    setSaving(false);
    if (!saved) return; // the page said why; the card stays open with the form as it was
    setSavedNotice(true);
    setTimeout(() => {
      setSavedNotice(false);
      onClose();
    }, 550);
  };

  const handleConfirm = async () => {
    if (saving || !onConfirm) return;
    setSaving(true);
    const confirmed = await onConfirm();
    setSaving(false);
    if (confirmed) onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px] dark:bg-black/60"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="validation-modal-title"
    >
      <div
        className="flex max-h-[90vh] w-full max-w-[820px] flex-col overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-5 shadow-[0_12px_36px_rgba(0,0,0,0.18)] dark:shadow-[0_16px_44px_rgba(0,0,0,0.55)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2
                id="validation-modal-title"
                className="text-[20px] font-medium tracking-[-0.015em] leading-tight text-[var(--text-primary)]"
              >
                {canReview ? "Validation Card Details" : "Product details"}
              </h2>
              {canReview &&
                (cvOutput.is_flagged ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--cta-soft-bg)] px-2.5 py-0.5 text-[11.5px] font-medium text-[var(--cta-soft-text)]">
                    <AlertTriangle className="h-3 w-3" />
                    <span>Flagged &middot; {cvOutput.flag_reason || "Review"}</span>
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--success-bg)] px-2.5 py-0.5 text-[11.5px] font-medium text-[var(--success-text)]">
                    <Check className="h-3 w-3" strokeWidth={2.5} />
                    <span>Passed (&ge; {MILK_FLAG_THRESHOLD.toFixed(2)})</span>
                  </span>
                ))}
            </div>
            <p className="mt-1 text-[13px] font-normal text-[var(--text-muted)]">
              {canReview ? (
                <>
                  CV Output reading{" "}
                  <span className="font-mono text-[12px] text-[var(--text-secondary)]">{cvOutput.reading_id}</span>
                </>
              ) : (
                (cvOutput.sku_name ?? product.name)
              )}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="h-[18px] w-[18px]" strokeWidth={2} />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="mt-4 flex-1 space-y-3 overflow-y-auto pr-0.5">
          {/* The numbers: a viewer needs the count and when it was read; the team also the model's own numbers */}
          <div className={`grid grid-cols-2 gap-3 ${canReview ? "sm:grid-cols-4" : ""}`}>
            <div className={PILL}>
              <p className="text-[11px] font-normal text-[var(--text-muted)]">{canReview ? "Unit Count (Frame)" : "Units"}</p>
              <p className="mt-0.5 text-[15px] font-semibold tabular-nums text-[var(--text-primary)]">
                {product.notInView ? (
                  "–"
                ) : (
                  <>
                    {cvOutput.unit_count}{" "}
                    <span className="text-[12px] font-normal text-[var(--text-muted)]">
                      {cvOutput.unit_count === 1 ? "unit" : "units"}
                    </span>
                  </>
                )}
              </p>
            </div>

            {!canReview && (
              <div className={PILL}>
                <p className="text-[11px] font-normal text-[var(--text-muted)]">Read at</p>
                <p className="mt-0.5 text-[15px] font-semibold tabular-nums text-[var(--text-primary)]">{when(cvOutput.capture_timestamp)}</p>
              </div>
            )}

            {canReview && (
              <>
                <div className={PILL}>
                  <p className="text-[11px] font-normal text-[var(--text-muted)]">Confidence Score</p>
                  <p className="mt-0.5 text-[15px] font-semibold tabular-nums text-[var(--text-primary)]">
                    {cvOutput.confidence_score.toFixed(2)}{" "}
                    <span className="text-[12px] font-normal text-[var(--text-muted)]">({confidencePct}%)</span>
                  </p>
                </div>

                <div className={PILL}>
                  <p className="text-[11px] font-normal text-[var(--text-muted)]">CV Flag Result</p>
                  <p className="mt-0.5 text-[15px] font-semibold text-[var(--text-primary)]">
                    {cvOutput.is_flagged ? "Flagged" : "Pass"}
                  </p>
                </div>

                <div className={PILL}>
                  <p className="text-[11px] font-normal text-[var(--text-muted)]">Audit Status</p>
                  <p className="mt-0.5 inline-flex items-center gap-1.5 text-[15px] font-semibold text-[var(--text-primary)]">
                    <span>{auditStatus}</span>
                    {auditStatus === "Validated" && (
                      <Check className="h-4 w-4 text-[var(--success-text)]" strokeWidth={2.5} />
                    )}
                  </p>
                </div>
              </>
            )}
          </div>
          {product.reviewQueueKey && (
            <p
              data-from-queue
              role="status"
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-3.5 py-2.5 text-[12.5px] leading-[1.45] text-[var(--cta-soft-text)]"
            >
              From the review queue: this is the doubtful reading of {cvOutput.capture_timestamp.slice(11, 16)} on{" "}
              {cvOutput.capture_timestamp.slice(8, 10)}/{cvOutput.capture_timestamp.slice(5, 7)}, not the
              product&apos;s latest one. Saving a correction checks it off.
            </p>
          )}
          {lastSeen && (
            <p
              data-last-seen
              role="status"
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-3.5 py-2.5 text-[12.5px] leading-[1.45] text-[var(--cta-soft-text)]"
            >
              {lastSeen}
            </p>
          )}

          {/* The frame of this reading, zoomed on the product, with its boxes numbered */}
          <div data-card-frame className="overflow-hidden rounded-xl border border-[var(--border-subtle)]">
            {frameAvailable && loaded && region ? (
              <button
                type="button"
                data-card-frame-open
                title="Open the frame large"
                onClick={() => void openViewer()}
                className="relative block w-full cursor-zoom-in bg-[#0B0B0D]"
              >
                <svg
                  viewBox={`${region.x} ${region.y} ${region.w} ${region.h}`}
                  preserveAspectRatio="xMidYMid meet"
                  className="block max-h-[300px] w-full"
                  role="img"
                  aria-label={`Frame with ${boxes.length} boxes`}
                >
                  <image href={loaded.url} x={0} y={0} width={loaded.w} height={loaded.h} />
                  {boxes.map(([x, y, w, h], i) => (
                    <g key={`${i}-${x}-${y}`}>
                      <rect
                        data-box
                        x={x}
                        y={y}
                        width={w}
                        height={h}
                        fill="none"
                        stroke="#FF4000"
                        strokeWidth={2}
                        vectorEffect="non-scaling-stroke"
                      />
                      <text
                        x={x}
                        y={Math.max(y - labelSize * 0.3, labelSize)}
                        fontSize={labelSize}
                        fontWeight={700}
                        fill="#FF4000"
                        stroke="#FFFFFF"
                        strokeWidth={labelSize / 6}
                        paintOrder="stroke"
                      >
                        {i + 1}
                      </text>
                    </g>
                  ))}
                </svg>
                <span className="absolute right-2 top-2 inline-flex items-center gap-1 rounded-full bg-black/70 px-2.5 py-1 text-[11px] font-medium text-white">
                  <ZoomIn className="h-3.5 w-3.5" />
                  Open large
                </span>
              </button>
            ) : frameLoading ? (
              <div data-card-frame-message className="flex justify-center bg-[var(--surface-subtle)] px-4 py-8">
                <Skeleton className="h-[14px] w-[124px]" />
              </div>
            ) : (
              <p data-card-frame-message className="bg-[var(--surface-subtle)] px-4 py-8 text-center text-[12.5px] text-[var(--text-muted)]">
                {!frameAvailable
                  ? frameReason
                  : shown && "failed" in shown
                    ? "The frame could not be loaded."
                    : "Loading the frame…"}
              </p>
            )}
            {frameAvailable && (
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-3.5 py-2 text-[12px] text-[var(--text-muted)]">
                <span>
                  {boxes.length} {boxes.length === 1 ? "box" : "boxes"} in the frame of {when(cvOutput.capture_timestamp)}
                </span>
                {cvOutput.faces_blurred > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--surface-pill)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--text-secondary)]">
                    <ShieldCheck className="h-3 w-3" />
                    Faces blurred: {cvOutput.faces_blurred}
                  </span>
                )}
              </p>
            )}
          </div>

          {/* The product, from the SKU master */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-4">
            <h3 className="text-[13px] font-medium text-[var(--text-primary)]">Product</h3>
            <dl className="mt-3 space-y-2.5 text-[13px]">
              <div className={ROW}>
                <dt className="text-[var(--text-muted)]">Product name</dt>
                <dd className="font-normal text-[var(--text-primary)]">{cvOutput.sku_name ?? "Unrecognized"}</dd>
              </div>
              <div className={ROW}>
                <dt className="text-[var(--text-muted)]">Brand / Manufacturer</dt>
                <dd className="font-normal text-[var(--text-primary)]">{product.brandManufacturer}</dd>
              </div>
              <div className={ROW}>
                <dt className="text-[var(--text-muted)]">Category &amp; Pack</dt>
                <dd className="font-normal text-[var(--text-primary)]">
                  {product.categoryPath} &middot; {product.packType} ({product.packSize})
                </dd>
              </div>
              {canReview && (
                <>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">SKU Code / Alias</dt>
                    <dd className="flex flex-wrap items-center gap-2 font-normal text-[var(--text-primary)]">
                      <span>{product.skuCode}</span>
                      <span className="rounded-md bg-[var(--surface-pill)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                        {product.modelAlias}
                      </span>
                    </dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Barcode</dt>
                    <dd className="font-mono text-[12.5px] text-[var(--text-primary)]">{product.barcode}</dd>
                  </div>
                </>
              )}
            </dl>
          </div>

          {/* Human Audit & Correction (the team only) */}
          {canReview && (
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-[13px] font-medium text-[var(--text-primary)]">Human Audit &amp; Correction</h3>
                <span className="text-[11.5px] text-[var(--text-muted)]">
                  Audit Accuracy:{" "}
                  <strong className="font-medium text-[var(--text-primary)]">{audit.accuracy ?? "Not audited yet"}</strong>
                </span>
              </div>
              <dl className="mt-3 space-y-2.5 text-[13px]">
                <div className={`${ROW} items-center`}>
                  <dt className="text-[var(--text-muted)]">Expected Label</dt>
                  <dd>
                    <input
                      type="text"
                      aria-label="Expected Label"
                      value={expectedLabel}
                      onChange={(e) => setExpectedLabel(e.target.value)}
                      className="h-9 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--canvas-bg)] px-3 text-[13px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--text-muted)] focus:outline-none"
                    />
                  </dd>
                </div>
                <div className={`${ROW} items-center`}>
                  <dt className="text-[var(--text-muted)]">Mismatch Type</dt>
                  <dd>
                    <select
                      aria-label="Mismatch Type"
                      value={mismatchType}
                      onChange={(e) => setMismatchType(e.target.value)}
                      className="h-9 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--canvas-bg)] px-3 text-[13px] text-[var(--text-primary)] focus:border-[var(--text-muted)] focus:outline-none"
                    >
                      {MISMATCH_TYPE_OPTIONS.map((opt) => (
                        <option
                          key={opt}
                          value={opt}
                          className="bg-[var(--surface-elevated)] text-[var(--text-primary)]"
                        >
                          {opt}
                        </option>
                      ))}
                    </select>
                  </dd>
                </div>
                <div className={ROW}>
                  <dt className="text-[var(--text-muted)]">Reviewed At</dt>
                  <dd className="font-normal text-[var(--text-primary)]">{audit.reviewedAt ?? "Not yet reviewed"}</dd>
                </div>
              </dl>
            </div>
          )}

          {/* The fields of the CV Output row and of the capture: for tracing a reading, closed until asked for */}
          <details data-technical className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)]">
            <summary className="cursor-pointer select-none px-4 py-3 text-[13px] font-medium text-[var(--text-primary)]">
              Technical details
            </summary>
            <div className="space-y-4 border-t border-[var(--border-subtle)] px-4 py-4">
              <div>
                <h3 className="text-[12.5px] font-medium text-[var(--text-secondary)]">CV Detection Output</h3>
                <dl className="mt-2.5 space-y-2.5 text-[13px]">
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Detection Method</dt>
                    <dd className="font-normal text-[var(--text-primary)]">{cvOutput.detection_method}</dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Flag Status &amp; Reason</dt>
                    <dd className="font-normal text-[var(--text-primary)]">
                      {cvOutput.is_flagged ? (
                        <span className="font-medium text-[var(--cta-soft-text)]">
                          Flagged &middot; {cvOutput.flag_reason || "Low Confidence"}
                        </span>
                      ) : (
                        <span className="font-medium text-[var(--success-text)]">Not flagged</span>
                      )}
                    </dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Bounding Boxes ({boxes.length})</dt>
                    <dd className="space-y-1.5">
                      <div className="flex flex-wrap gap-1.5">
                        {boxes.map((box, idx) => (
                          <span
                            key={idx}
                            className="rounded-md border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]"
                          >
                            [{box.join(", ")}]
                          </span>
                        ))}
                      </div>
                      <p className="text-[11px] text-[var(--text-muted)]">
                        Format: [x, y, width, height] in original {cvOutput.frame_w}&times;{cvOutput.frame_h}px frame
                      </p>
                    </dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Processing Time</dt>
                    <dd className="font-normal text-[var(--text-primary)]">
                      {/* a reading opened from the review queue does not carry its processing time */}
                      {cvOutput.processing_time_ms > 0 ? `${cvOutput.processing_time_ms} ms` : "—"}
                    </dd>
                  </div>
                </dl>
              </div>

              <div>
                <h3 className="text-[12.5px] font-medium text-[var(--text-secondary)]">Capture</h3>
                <dl className="mt-2.5 space-y-2.5 text-[13px]">
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Reading ID</dt>
                    <dd className="font-mono text-[12px] text-[var(--text-primary)]">{cvOutput.reading_id}</dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Capture ID</dt>
                    <dd className="font-mono text-[12px] text-[var(--text-primary)]">{cvOutput.capture_id}</dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Store / Camera / Source</dt>
                    <dd className="font-normal text-[var(--text-primary)]">
                      {cvOutput.store_id} &middot; {cvOutput.camera_id} &middot; {cvOutput.capture_source}
                    </dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Capture Timestamp</dt>
                    <dd className="font-mono text-[12px] text-[var(--text-primary)]">{cvOutput.capture_timestamp}</dd>
                  </div>
                  <div className={ROW}>
                    <dt className="text-[var(--text-muted)]">Frame file</dt>
                    <dd className="break-all font-mono text-[11.5px] text-[var(--text-primary)]">{cvOutput.image_key}</dd>
                  </div>
                </dl>
              </div>
            </div>
          </details>
        </div>

        {/* Footer */}
        <div className="mt-4 flex flex-wrap items-center justify-end gap-3 pt-1">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="inline-flex h-9 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-4 text-[13px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] cursor-pointer"
            >
              Close
            </button>
            {canReview && !changed && product.reviewQueueKey && onConfirm && (
              <button
                type="button"
                data-confirm-reading
                disabled={saving}
                onClick={() => void handleConfirm()}
                className="inline-flex h-9 items-center justify-center rounded-full border border-[var(--success-text)]/40 bg-[var(--success-bg)] px-4 text-[13px] font-medium text-[var(--success-text)] transition-colors hover:opacity-90 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
              >
                {saving ? "Confirming…" : "Confirm reading"}
              </button>
            )}
            {canReview && (
              <button
                type="button"
                data-save-correction
                disabled={saveButton.disabled}
                onClick={() => void handleSave()}
                className="inline-flex h-9 items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
              >
                {saveButton.text}
              </button>
            )}
          </div>
          {canReview && !changed && (
            <p data-nothing-changed className="w-full text-right text-[12px] leading-[1.45] text-[var(--text-muted)]">
              Nothing changed yet. Change the label or the mismatch type to save a correction
              {product.reviewQueueKey && onConfirm ? ", or confirm the reading as it is." : "."}
            </p>
          )}
        </div>
      </div>
      {viewer && cvOutput.frame_url && (
        <FrameViewer
          url={cvOutput.frame_url}
          boxes={boxes}
          readingId={cvOutput.reading_id}
          captureTimestamp={cvOutput.capture_timestamp}
          unitCount={cvOutput.unit_count}
          confidence={cvOutput.confidence_score}
          facesBlurred={cvOutput.faces_blurred}
          notice={viewer.notice}
          onImageError={() => void handleFrameError()}
          onClose={() => setViewer(null)}
        />
      )}
    </div>
  );
}
