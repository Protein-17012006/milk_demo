// "Signs that need no labels", a part that opens by itself while the camera counts: the newest day beside the usual level
// of the same hours (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { SIGNS_END, signsOpen, signsTitle, signsView } from "@/lib/model-signs";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function Signs({ page, counting }: { page: ApiModelPage; counting: boolean }) {
  const view = page.signs ? signsView(page.signs, page.days) : null;
  return (
    <div data-model-fold="signs">
      <Fold title={signsTitle(page.signs)} standOpen={signsOpen(counting, page)}>
        {view ? (
          <table className="w-full text-left text-body text-[var(--text-primary)]">
            <caption className="sr-only">The newest day beside the usual level of the same hours</caption>
            <thead className="border-b border-[var(--border-subtle)] text-note text-[var(--text-muted)]">
              <tr>
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  Sign
                </th>
                <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                  {view.now}
                </th>
                <th scope="col" className="py-1.5 text-right font-medium">
                  {view.usual}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {view.rows.map((row) => (
                <tr key={row.label}>
                  <th scope="row" className="py-1.5 pr-3 font-normal text-[var(--text-secondary)]">
                    {row.label}
                  </th>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{row.value}</td>
                  <td className="py-1.5 text-right tabular-nums">{row.usual}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <NoData>Nothing to compare yet.</NoData>
        )}
        <p className="mt-2 text-note text-[var(--text-muted)]">{SIGNS_END}</p>
      </Fold>
    </div>
  );
}
