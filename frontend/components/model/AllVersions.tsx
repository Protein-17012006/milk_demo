// "All versions", a part that opens: every version of the camera with its dates, its score and its labelled photos (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { allVersionRows } from "@/lib/model-versions";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function AllVersions({ page }: { page: ApiModelPage }) {
  const rows = allVersionRows(page);
  return (
    <div data-model-fold="versions">
      <Fold title="All versions">
        {rows.length === 0 ? (
          <NoData>No version recorded yet.</NoData>
        ) : (
          <ul className="divide-y divide-[var(--border-subtle)] text-body text-[var(--text-secondary)]">
            {rows.map((row) => (
              <li key={row.id} className="py-2.5 first:pt-1">
                <p className="flex flex-wrap items-baseline gap-x-2">
                  <span
                    className={`font-medium text-[var(--text-primary)] [overflow-wrap:anywhere] ${row.raw ? "font-mono" : ""}`}
                  >
                    {row.name}
                  </span>
                  <span className="[overflow-wrap:anywhere]">{row.about}</span>
                </p>
                {row.score && <p>{row.score}</p>}
                <p className="text-note text-[var(--text-muted)]">
                  {row.labels}
                  {!row.raw && <span className="font-mono [overflow-wrap:anywhere]"> {row.id}</span>}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Fold>
    </div>
  );
}
