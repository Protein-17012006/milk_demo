// "What you can rely on": the name, the count, zero (3.5).

import React from "react";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage } from "@/lib/api-types";
import { trustLines } from "@/lib/model-score";
import { NoData } from "./NoData";

export function RelyOn({ page }: { page: ApiModelPage }) {
  const lines = page.trust ? trustLines(page.trust, page.sku_names) : [];
  return (
    <Card title="What you can rely on" data-model-rely>
      {lines.length > 0 ? (
        <div className="grid gap-x-7 gap-y-3 lg:grid-cols-3">
          {lines.map((line) => (
            <p key={line.head} className="text-body text-[var(--text-secondary)]">
              <strong className="font-medium text-[var(--text-primary)]">{line.head}</strong> {line.text}
            </p>
          ))}
        </div>
      ) : (
        <NoData>Not enough labelled photos yet.</NoData>
      )}
    </Card>
  );
}
