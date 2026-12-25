// "Signs that need no labels": today beside the usual level of the same hours; open while the camera counts (3.7).

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";
import { Fold } from "./Fold";
import { NoData } from "./NoData";

export function Signs({ page, counting }: { page: ApiModelPage; counting: boolean }) {
  return (
    <div data-model-fold="signs">
      <Fold title="Signs that need no labels" standOpen={counting}>
        <NoData>{page.signs ? "Not drawn yet." : "Nothing to compare yet."}</NoData>
      </Fold>
    </div>
  );
}
