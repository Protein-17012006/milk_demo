"use client";

// For each product: there, right, missed, what it was called instead, and "Said 0, but it was there" (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { productRows, type ProductRow } from "@/lib/model-products";
import { FOCUS } from "@/components/ui/Button";
import { Fold } from "./Fold";
import { NoData } from "./NoData";
import { useOpenPhotos } from "./photos-context";

const HEADS = ["Product", "On the shelf", "Right", "Missed", "Called something else", "Said 0, but it was there"];
// one line a product on a wide screen; below that each product is a small list of "heading: value"
const ROW = "grid gap-x-3 lg:grid-cols-[minmax(0,1.5fr)_5.5rem_minmax(0,1.1fr)_4rem_minmax(0,1.5fr)_minmax(0,1fr)]";
const CELL = "flex items-baseline justify-between gap-x-4 py-0.5 tabular-nums max-lg:text-right lg:block lg:py-0";
/** A number or a list where the model was wrong: orange, and it opens those photos. */
const WRONG = `cursor-pointer rounded-[3px] text-left font-medium text-[var(--cta-soft-text)] underline decoration-[var(--mark)] underline-offset-4 max-lg:py-1.5 max-lg:text-right ${FOCUS}`;

function Cell({ head, children }: { head: string; children: React.ReactNode }) {
  return (
    <div role="cell" className={CELL}>
      {/* on a wide screen the column says this */}
      <span aria-hidden="true" className="shrink-0 text-left text-note text-[var(--text-muted)] lg:hidden">
        {head}
      </span>
      <span className="min-w-0">{children}</span>
    </div>
  );
}

function Product({ row }: { row: ProductRow }) {
  const open = useOpenPhotos();
  return (
    <div role="row" data-model-product={row.sku} className={`${ROW} border-t border-[var(--border-subtle)] py-2`}>
      <div role="rowheader" className="font-medium text-[var(--text-primary)] max-lg:pb-1">
        {row.name}
        {row.offPlan && <div className="text-note font-normal text-[var(--text-muted)]">(not on the shelf plan)</div>}
      </div>
      <Cell head={HEADS[1]}>{row.units}</Cell>
      <Cell head={HEADS[2]}>
        {/* a day is not broken over two lines */}
        {row.right.text.split(" · ").map((part, i) => (
          <React.Fragment key={part}>
            {i > 0 && " · "}
            <span className="whitespace-nowrap">{part}</span>
          </React.Fragment>
        ))}
        {row.right.share && <strong className="ml-2 font-medium text-[var(--text-primary)]">{row.right.share}</strong>}
      </Cell>
      <Cell head={HEADS[3]}>
        {row.missed ? (
          <button
            type="button"
            className={WRONG}
            aria-label={`${row.missed.toLocaleString("en-US")} missed, ${row.name}. See the photos`}
            onClick={() => open({ sku: row.sku, kind: "missed" })}
          >
            {row.missed.toLocaleString("en-US")}
          </button>
        ) : (
          "0"
        )}
      </Cell>
      <Cell head={HEADS[4]}>
        {row.called.total ? (
          <button
            type="button"
            className={WRONG}
            aria-label={`${row.called.total.toLocaleString("en-US")} called something else, ${row.name}: ${row.called.text}. See the photos`}
            onClick={() => open({ sku: row.sku, kind: "wrong_name" })}
          >
            {row.called.text}
          </button>
        ) : (
          row.called.text
        )}
      </Cell>
      <Cell head={HEADS[5]}>{row.zero}</Cell>
    </div>
  );
}

export function ByProduct({ page }: { page: ApiModelPage }) {
  const rows = productRows(page);
  return (
    <div data-model-fold="products">
      <Fold title="By product">
        {rows?.length ? (
          <div role="table" aria-label="By product" className="text-body text-[var(--text-secondary)]">
            <div role="row" className={`${ROW} pb-1.5 text-note text-[var(--text-muted)] max-lg:sr-only`}>
              {HEADS.map((head) => (
                <div key={head} role="columnheader">
                  {head}
                </div>
              ))}
            </div>
            {rows.map((row) => (
              <Product key={row.sku} row={row} />
            ))}
          </div>
        ) : (
          <NoData>{page.camera_id ? "Not enough labelled photos to say how each product does." : "No camera yet."}</NoData>
        )}
      </Fold>
    </div>
  );
}
