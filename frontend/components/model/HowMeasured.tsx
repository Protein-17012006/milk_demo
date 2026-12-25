// What the numbers are counted from and what they cannot say (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function HowMeasured({ page }: { page: ApiModelPage }) {
  return (
    <div data-model-fold="measured">
      <Fold title="How this is measured">
        <NoData>{page.camera_id ? "Not drawn yet." : "No camera yet."}</NoData>
      </Fold>
    </div>
  );
}
