"use client";

// Export: one quiet button at the right of a page's title. Its panel says which file it is, takes the first and last
// day, waits while the file is written, then the browser downloads it.

import React, { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import type { ApiExportLink } from "@/lib/api";
import { EXPORT_FILES, earliestExportDay, exportDoneText, exportRangeError, exportStart, type ExportKind, type ExportRange } from "@/lib/export-ui";
import { ictDay } from "@/lib/time";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";

interface ExportCsvButtonProps {
  kind: ExportKind;
  /** The time of the last reading (ISO, UTC+7): the panel opens on its day. null: there is none yet. undefined: not
   * known, because the page is still reading or could not read; the button waits. */
  lastReading: string | null | undefined;
  /** Asks the backend to write the file; resolves to its download link. */
  request: (kind: ExportKind, range: ExportRange) => Promise<ApiExportLink>;
}

export function ExportCsvButton({ kind, lastReading, request }: ExportCsvButtonProps) {
  // openedAt: "today" and the oldest day on offer are read from the moment the panel was opened
  const [openedAt, setOpenedAt] = useState<Date | null>(null);
  const [chosen, setChosen] = useState<ExportRange | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const open = openedAt !== null;

  // the button may stand at the foot of the page: what opens under it, and what it then says, come into sight
  useEffect(() => {
    if (open) panel.current?.scrollIntoView({ block: "nearest" });
  }, [open, result]);

  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpenedAt(null);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenedAt(null);
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const start = openedAt ? exportStart(openedAt, lastReading ?? null) : null;
  const range = chosen ?? start?.range ?? null;
  const problem = openedAt && range ? exportRangeError(range, openedAt) : null;

  const setDay = (end: keyof ExportRange, value: string) => {
    if (range) setChosen({ ...range, [end]: value });
    setResult(null);
  };

  const download = async () => {
    if (!range || problem || busy) return;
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
      setResult({ ok: true, text: exportDoneText(link.rows, range) });
    } catch {
      setResult({ ok: false, text: "The file could not be made. Try again, or choose fewer days." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={ref} className="relative">
      <Button
        data-export-open={kind}
        icon={Download}
        disabled={lastReading === undefined}
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => {
          setChosen(null);
          setResult(null);
          setOpenedAt(open ? null : new Date());
        }}
      >
        Export
      </Button>

      {openedAt && start && (
        <div
          ref={panel}
          data-export-panel
          role="dialog"
          aria-label={EXPORT_FILES[kind]}
          className="absolute right-0 top-[calc(100%+6px)] z-40 scroll-my-4 w-[300px] max-md:w-[330px] max-w-[calc(100vw-40px)] rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-4 text-left shadow-[0_8px_24px_rgba(0,0,0,0.12)] dark:shadow-[0_12px_32px_rgba(0,0,0,0.5)]"
        >
          <p className="text-body font-medium text-[var(--text-primary)]">{EXPORT_FILES[kind]}</p>
          {start.nothing || !range ? (
            <p data-export-nothing className="mt-1 text-body text-[var(--text-secondary)]">
              {start.nothing}
            </p>
          ) : (
            <>
              <div className="mt-2.5 grid grid-cols-2 gap-2.5 max-[350px]:grid-cols-1">
                {(["from", "to"] as const).map((end) => (
                  <TextField
                    key={end}
                    type="date"
                    label={end === "from" ? "From" : "To"}
                    data-export-day={end}
                    value={range[end]}
                    min={earliestExportDay(openedAt)}
                    max={ictDay(openedAt)}
                    onChange={(e) => setDay(end, e.target.value)}
                  />
                ))}
              </div>
              {problem && (
                <p role="alert" data-export-error className="mt-2 text-note text-[var(--danger-text)]">
                  {problem}
                </p>
              )}
              <Button kind="main" block busy={busy} disabled={Boolean(problem)} data-export-download onClick={() => void download()} className="mt-3">
                {busy ? "Making the file…" : "Download"}
              </Button>
            </>
          )}
          {result && (
            <p
              role={result.ok ? "status" : "alert"}
              data-export-result={result.ok ? "done" : "error"}
              className={`mt-2 text-note ${result.ok ? "text-[var(--success-text)]" : "text-[var(--danger-text)]"}`}
            >
              {result.text}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
