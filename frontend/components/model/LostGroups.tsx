"use client";

// The groups the lost units fall into, most lost first: a column each on a wide screen, a row each on a narrow one (3.3).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { MODEL_RULES } from "@/lib/model-page";
import { listedSkus } from "@/lib/model-groups";
import { LostGroup } from "./LostGroup";

export function LostGroups({ page }: { page: ApiModelPage }) {
  if (!page.groups?.length) return null;
  const groups = [...page.groups].sort((a, b) => b.lost - a.lost);
  const among = listedSkus(page.products, page.days);
  return (
    <>
      {/* where the funnel opens out */}
      <div data-funnel-band aria-hidden="true" className="!mt-0 h-5 max-lg:hidden" />
      <ul
        aria-label="Where the lost units are"
        style={{ "--n": groups.length } as React.CSSProperties}
        className="!mt-1 max-lg:!mt-3 max-lg:space-y-4 lg:grid lg:grid-cols-[repeat(var(--n),minmax(0,1fr))] lg:grid-rows-[repeat(5,auto)] lg:gap-x-3.5"
      >
        {groups.map((group) => (
          <LostGroup key={group.key} group={group} page={page} among={among} />
        ))}
      </ul>
      <p className="text-note text-[var(--text-muted)]">
        Bars: share missed or misnamed each day. Pale: fewer than {MODEL_RULES.fewUnits} units that day. Dashed: none on the shelf that day.
      </p>
    </>
  );
}
