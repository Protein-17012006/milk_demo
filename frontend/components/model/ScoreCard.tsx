"use client";

// The first card of the Model page: of 100 units, how many are right, missed and called something else (3.3).

import React from "react";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage } from "@/lib/api-types";
import { noScoreText } from "@/lib/model-page";
import { LostGroups } from "./LostGroups";
import { NoData } from "./NoData";
import { useOpenPhotos } from "./photos-context";

export function ScoreCard({ page }: { page: ApiModelPage }) {
  const open = useOpenPhotos();
  const score = page.score;
  const of100 = score && score.state !== "none" ? score.of_100 : null;
  return (
    <Card title="Of 100 units you can see on the shelf" data-model-score data-state={score?.state ?? "none"}>
      {of100 ? (
        <p className="flex gap-4 text-body">
          <span data-model-number="right">{of100[0]} right</span>
          <button type="button" data-model-number="missed" onClick={() => open({ kind: "missed" })}>
            {of100[1]} missed
          </button>
          <button type="button" data-model-number="wrong" onClick={() => open({ kind: "wrong_name" })}>
            {of100[2]} called something else
          </button>
        </p>
      ) : (
        <NoData>{score ? noScoreText(score) : "No score yet: no version is live."}</NoData>
      )}
      <LostGroups page={page} />
    </Card>
  );
}
