// How a product's stock stands, in the site's words (four, and "Check the shelf" for a 0 the camera contradicts), each with a small gauge of how full its place is, so it is read
// without the colour too. Red and orange mean now: on an old reading the word and the gauge stay and the colour goes.

import React from "react";
import { stockStatusLabel, type StockStatus } from "@/lib/shelf-now";

/** The colour of what is short, as the name of a variable. */
export const stockColor = (status: StockStatus, old: boolean): string =>
  old || status === "IN_STOCK" || status === "NOT_IN_VIEW" ? "--text-secondary" : status === "OOS" ? "--out" : "--low";

/** Full, nearly empty, empty, or unknown. */
function Gauge({ status }: { status: StockStatus }) {
  if (status === "IN_STOCK") return <span aria-hidden="true" className="block h-[15px] w-[9px] shrink-0 rounded-[2px] bg-current opacity-70" />;
  return (
    <span aria-hidden="true" className={`flex h-[15px] w-[9px] shrink-0 flex-col justify-end rounded-[2px] border-[1.5px] border-current ${status === "NOT_IN_VIEW" ? "border-dashed" : ""}`}>
      {status === "LOW" && <span className="block h-1/3 bg-current" />}
    </span>
  );
}

interface StockStateProps {
  status: StockStatus;
  /** The count is 0, but the camera saw the product again since. */
  check?: boolean;
  old?: boolean;
  className?: string;
}

export function StockState({ status, check = false, old = false, className = "" }: StockStateProps) {
  const short = status === "OOS" || status === "LOW";
  return (
    <span
      data-stock-state={status}
      data-check={check || undefined}
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-body ${short ? "font-semibold" : ""} ${className}`}
      style={{ color: `var(${stockColor(status, old)})` }}
    >
      <Gauge status={status} />
      {stockStatusLabel(status, check)}
    </span>
  );
}
