"use client";

// The store list and the product list, imported from a file (administrators). The answer stands under the button that
// was pressed.

import React, { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Notice } from "@/components/ui/Notice";
import { ApiError, type createApiClient } from "@/lib/api";
import { count } from "@/lib/format";
import { parseImportFile } from "@/lib/import-parse";

type Api = ReturnType<typeof createApiClient>;
type Rows = Record<string, unknown>[];

interface ImportFilesProps {
  api: Api;
  storeIds: string[];
  /** Stores, products and plans are read again. */
  onImported: () => void;
}

export function ImportFiles({ api, storeIds, onImported }: ImportFilesProps) {
  return (
    <Card>
      <details>
        <summary className="cursor-pointer text-title font-medium max-md:py-2">Import files</summary>
        <div className="mt-3 space-y-3 text-body text-[var(--text-secondary)]">
          <div className="grid gap-3 sm:grid-cols-2">
            <ImportButton
              label="Store list"
              name="store-list"
              send={(rows) => api.importStoreList(rows)}
              done={(n) => `Imported ${count(n, "store")}.`}
              onImported={onImported}
            />
            <ImportButton
              label="Product list (SKU Master)"
              name="sku-master"
              send={(rows) => api.importSkuMaster(rows)}
              done={(n) => `Imported ${count(n, "product")} into the SKU master.`}
              onImported={onImported}
            />
          </div>
          <p>Only the columns in the file change; an empty cell changes nothing.</p>
          {storeIds.map((id) => (
            <p key={id} className="break-all">
              Store code: {id}
            </p>
          ))}
        </div>
      </details>
    </Card>
  );
}

function ImportButton({
  label,
  name,
  send,
  done,
  onImported,
}: {
  label: string;
  name: "store-list" | "sku-master";
  send: (rows: Rows) => Promise<{ imported: number }>;
  done: (imported: number) => string;
  onImported: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ text: string; failed: boolean } | null>(null);

  const choose = async (file: File) => {
    setBusy(true);
    setResult(null);
    try {
      const rows = parseImportFile(file.name, await file.text());
      if (rows.length === 0) {
        setResult({ text: "The file has no rows.", failed: true });
      } else {
        setResult({ text: done((await send(rows)).imported), failed: false });
        onImported();
      }
    } catch (err) {
      // anything but the API's own words is a file that could not be read
      setResult({ text: err instanceof ApiError ? err.message : "The file could not be imported.", failed: true });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2">
      <Button block icon={Upload} busy={busy} onClick={() => input.current?.click()}>
        {label}
      </Button>
      <input
        ref={input}
        type="file"
        accept=".json,.csv"
        data-import={name}
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same file can be chosen again after a fix
          if (file) void choose(file);
        }}
      />
      {result && <Notice tone={result.failed ? "problem" : "info"}>{result.text}</Notice>}
    </div>
  );
}
