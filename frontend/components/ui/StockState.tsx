// How a product's stock stands, in the site's four words and their colours. Red and orange mean now: on an old
// reading the word stays and the colour goes.

import React from "react";
import { stockStatusLabel, type StockStatus } from "@/lib/shelf-now";

const COLORS: Record<StockStatus, string> = {
  OOS: "bg-[var(--danger-bg)] text-[var(--danger-text)]",
  LOW: "bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]",
  IN_STOCK: "bg-[var(--surface-pill)] text-[var(--text-secondary)]",
  NOT_IN_VIEW: "bg-[var(--surface-subtle)] text-[var(--text-muted)]",
};
const OLD = "bg-[var(--surface-pill)] text-[var(--text-secondary)]";

export function StockState({ status, old = false }: { status: StockStatus; old?: boolean }) {
  return (
    <span
      data-stock-state={status}
      className={`inline-block w-[94px] shrink-0 rounded-full py-0.5 text-center text-note font-medium ${old ? OLD : COLORS[status]}`}
    >
      {stockStatusLabel(status)}
    </span>
  );
}
