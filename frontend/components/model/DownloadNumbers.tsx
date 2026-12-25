// The CSV file of the client's KPIs, by product and by day (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function DownloadNumbers({ page }: { page: ApiModelPage }) {
  return (
    <div data-model-fold="download">
      <Fold title="Download the numbers">
        <NoData>{page.camera_id ? "Not drawn yet." : "No camera yet."}</NoData>
      </Fold>
    </div>
  );
}
