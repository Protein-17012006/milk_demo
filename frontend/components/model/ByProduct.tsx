// For each product: there, right, missed, what it was called instead, and "Said 0, but it was there" (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function ByProduct({ page }: { page: ApiModelPage }) {
  return (
    <div data-model-fold="products">
      <Fold title="By product">
        <NoData>{page.camera_id ? "Not drawn yet." : "No camera yet."}</NoData>
      </Fold>
    </div>
  );
}
