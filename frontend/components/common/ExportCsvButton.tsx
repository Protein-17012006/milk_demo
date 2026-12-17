"use client";

import React, { useEffect, useRef, useState } from "react";
import { Download, Loader2 } from "lucide-react";
import type { ApiExportLink } from "@/lib/api";
import {
  EXPORT_MAX_DAYS,
  defaultExportRange,
  earliestExportDay,
  exportDoneText,
  exportRangeError,
  ictDay,
  type ExportKind,
  type ExportRange,
} from "@/lib/export-ui";

interface ExportCsvButtonProps {
  kind: ExportKind;
  label: string;
  /** Classes of the opening button, so it keeps the look of the page it sits on. */
  className: string;
  /** Asks the backend to write the file; resolves to its download link. */
  request: (kind: ExportKind, range: ExportRange) => Promise<ApiExportLink>;
}

type Result = { outcome: "done" | "error"; text: string };

const DATE_INPUT =
  "mt-1 h-9 w-full rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-2.5 text-[12.5px] text-[var(--text-primary)] outline-none focus:border-[var(--text-muted)] dark:[color-scheme:dark]";

/** A CSV export: pick the first and last day, wait while the file is written, then the browser downloads it. */
export function ExportCsvButton({ kind, label, className, request }: ExportCsvButtonProps) {
  // openedAt: the moment the panel was opened; "today" and the oldest day on offer are read from it.
  const [openedAt, setOpenedAt] = useState<Date | null>(null);
  const [range, setRange] = useState<ExportRange | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const open = openedAt !== null;

  useEffect(() => {
    if (!open) return;
    function handleOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpenedAt(null);
    }
    function handleEsc(e: KeyboardEvent) {
      if (e.key === "Escape") setOpenedAt(null);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [open]);

  const toggle = () => {
    if (open) {
      setOpenedAt(null);
      return;
    }
    const now = new Date();
    setRange((prev) => prev ?? defaultExportRange(now));
    setResult(null);
    setOpenedAt(now);
  };

  const error = openedAt && range ? exportRangeError(range, openedAt) : null;

  const download = async () => {
    if (!range || error || busy) return;
    setBusy(true);
    setResult(null);
    try {
      const link = await request(kind, range);
      // The link carries "Content-Disposition: attachment", so the page stays where it is.
      const anchor = document.createElement("a");
      anchor.href = link.url;
      anchor.download = link.filename;
      anchor.rel = "noopener";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setResult({ outcome: "done", text: exportDoneText(link.rows, range) });
    } catch {
      setResult({ outcome: "error", text: "The file could not be prepared. Try again, or choose fewer days." });
    } finally {
      setBusy(false);
    }
  };

  const setDay = (end: keyof ExportRange, value: string) => {
    setRange((prev) => (prev ? { ...prev, [end]: value } : prev));
    setResult(null);
  };

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        data-export-open={kind}
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={toggle}
        className={className}
      >
        <Download className="h-[15px] w-[15px] shrink-0" strokeWidth={1.9} />
        <span>{label}</span>
      </button>

      {openedAt && range && (
        <div
          data-export-panel
          role="dialog"
          aria-label={label}
          className="absolute right-0 top-[calc(100%+6px)] z-40 w-[280px] rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-3.5 text-left shadow-[0_8px_24px_rgba(0,0,0,0.12)] dark:shadow-[0_12px_32px_rgba(0,0,0,0.45)]"
        >
          <div className="grid grid-cols-2 gap-2.5">
            <label className="block text-[11.5px] font-medium text-[var(--text-secondary)]">
              From
              <input
                type="date"
                data-export-from
                value={range.from}
                min={earliestExportDay(openedAt)}
                max={ictDay(openedAt)}
                onChange={(e) => setDay("from", e.target.value)}
                className={DATE_INPUT}
              />
            </label>
            <label className="block text-[11.5px] font-medium text-[var(--text-secondary)]">
              To
              <input
                type="date"
                data-export-to
                value={range.to}
                min={earliestExportDay(openedAt)}
                max={ictDay(openedAt)}
                onChange={(e) => setDay("to", e.target.value)}
                className={DATE_INPUT}
              />
            </label>
          </div>
          <p className="mt-2 text-[11px] leading-[1.4] text-[var(--text-muted)]">
            Times are in UTC+7. Captures are kept for {EXPORT_MAX_DAYS} days.
          </p>

          {error && (
            <p role="alert" data-export-error className="mt-2 text-[11.5px] leading-[1.4] text-[var(--danger-text)]">
              {error}
            </p>
          )}

          <button
            type="button"
            data-export-download
            disabled={Boolean(error) || busy}
            onClick={() => void download()}
            className="mt-2.5 inline-flex h-9 w-full items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)] disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
          >
            {busy && <Loader2 className="h-[14px] w-[14px] animate-spin" />}
            <span>{busy ? "Preparing the file…" : "Download"}</span>
          </button>

          {result && (
            <p
              role={result.outcome === "done" ? "status" : "alert"}
              data-export-result={result.outcome}
              className={`mt-2 text-[11.5px] leading-[1.4] ${
                result.outcome === "done" ? "text-[var(--success-text)]" : "text-[var(--danger-text)]"
              }`}
            >
              {result.text}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
