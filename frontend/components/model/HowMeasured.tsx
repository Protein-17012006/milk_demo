// What the numbers are counted from and what they cannot say (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { measuredText } from "@/lib/model-measured";
import { Fold } from "./Fold";

export function HowMeasured({ page }: { page: ApiModelPage }) {
  return (
    <div data-model-fold="measured">
      <Fold title="How this is measured">
        <div className="max-w-[80ch] space-y-2 pl-6 text-body text-[var(--text-secondary)]">
          {measuredText(page).map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
        </div>
      </Fold>
    </div>
  );
}
