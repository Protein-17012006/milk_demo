// "What you can rely on": the name, the count, zero (3.5).

import React from "react";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage } from "@/lib/api-types";
import { NoData } from "./NoData";

export function RelyOn({ page }: { page: ApiModelPage }) {
  const named = page.trust?.named_right;
  return (
    <Card title="What you can rely on" data-model-rely>
      {named ? (
        <p className="text-body">
          When it counts a unit, the name is right {named[0]} times of {named[1]}.
        </p>
      ) : (
        <NoData>No labelled photos to judge by yet.</NoData>
      )}
    </Card>
  );
}
