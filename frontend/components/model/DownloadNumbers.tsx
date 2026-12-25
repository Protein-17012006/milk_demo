"use client";

// The CSV file of the client's KPIs, by product and by day (3.7). The KPIs are read when the button is pressed, not before.

import React, { useState } from "react";
import { Download } from "lucide-react";
import { createApiClient } from "@/lib/api";
import type { ApiModelPage } from "@/lib/api-types";
import { useAuth } from "@/lib/auth";
import { csvFileName, modelCsv } from "@/lib/model-csv";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

/** Hands a text to the browser as a file. */
function save(name: string, text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // some browsers read the file after the click returns
  window.setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

function Numbers({ page }: { page: ApiModelPage }) {
  const { getIdToken } = useAuth();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  const download = async () => {
    setBusy(true);
    setDone(null);
    setFailed(false);
    try {
      // the KPIs of the live version, over everything labelled
      const summary = await createApiClient(getIdToken).getModelSummary(0, page.live_version ?? undefined);
      const name = csvFileName(page);
      save(name, modelCsv(page, summary));
      setDone(name);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2.5 pl-6 text-body text-[var(--text-secondary)]">
      <p className="max-w-[80ch]">
        The client&apos;s 12 KPIs of the live version with their targets and sample sizes, then the numbers by product and by
        day.
      </p>
      <Button size={32} icon={Download} busy={busy} onClick={() => void download()} data-model-download>
        Download CSV
      </Button>
      {failed && <Notice tone="problem">The numbers could not be loaded. Try again.</Notice>}
      <p role="status" className="text-note text-[var(--text-muted)]">
        {done && `Saved ${done}.`}
      </p>
    </div>
  );
}

export function DownloadNumbers({ page }: { page: ApiModelPage }) {
  return (
    <div data-model-fold="download">
      <Fold title="Download the numbers">
        {page.camera_id ? <Numbers page={page} /> : <NoData>No camera yet.</NoData>}
      </Fold>
    </div>
  );
}
