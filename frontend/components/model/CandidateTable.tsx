// The new version beside the live one on the same photos: what each drew and read, and where the run stands (3.6).

import React from "react";
import type { ApiModelCandidate } from "@/lib/api-types";
import type { SkuNames } from "@/lib/model-page";
import { candidateView } from "@/lib/model-versions";

export function CandidateTable({ candidate, names }: { candidate: ApiModelCandidate; names: SkuNames }) {
  const view = candidateView(candidate, names);
  return (
    <div data-model-candidate={candidate.now_status} className="max-w-[640px] text-body">
      <h3 className="font-medium text-[var(--text-primary)]">{view.heading}</h3>
      <table className="mt-2 w-full text-left text-[var(--text-primary)]">
        <caption className="sr-only">The live and the new version on the same photos</caption>
        <thead className="border-b border-[var(--border-subtle)] text-note text-[var(--text-muted)]">
          <tr>
            <th scope="col" className="py-1.5 pr-3 font-medium">
              <span className="sr-only">Photos</span>
            </th>
            <th scope="col" className="py-1.5 pr-3 text-right font-medium">
              Live
            </th>
            <th scope="col" className="py-1.5 text-right font-medium">
              New
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)]">
          {view.rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="py-1.5 pr-3 font-normal text-[var(--text-secondary)]">
                {row.label}
              </th>
              <td className="py-1.5 pr-3 text-right tabular-nums">{row.live}</td>
              <td className="py-1.5 text-right tabular-nums">{row.next}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-note text-[var(--text-muted)]">{view.note}</p>
      {view.verdict && <p className="mt-2 font-medium text-[var(--text-primary)]">{view.verdict}</p>}
      {view.stopped && <p className="mt-2 text-[var(--cta-soft-text)] [overflow-wrap:anywhere]">{view.stopped}</p>}
    </div>
  );
}
