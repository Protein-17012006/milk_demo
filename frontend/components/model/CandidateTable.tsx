// The new version beside the live one on the same photos, two columns "Live" and "New" (3.6).

import React from "react";
import type { ApiModelCandidate } from "@/lib/api-types";

export function CandidateTable({ candidate }: { candidate: ApiModelCandidate }) {
  return (
    <div data-model-candidate={candidate.now_status} className="text-body">
      New version: {candidate.now_status}.
    </div>
  );
}
