// Every version of the camera, newest first (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function AllVersions({ page }: { page: ApiModelPage }) {
  return (
    <div data-model-fold="versions">
      <Fold title="All versions">
        <NoData>{page.camera_id ? "Not drawn yet." : "No camera yet."}</NoData>
      </Fold>
    </div>
  );
}
