"use client";

// One day opened: missed and called something else by product, the readings, who labelled, its photos (3.4).

import React from "react";
import { Button } from "@/components/ui/Button";
import type { ApiModelDay, ApiModelPage } from "@/lib/api-types";
import { useOpenPhotos } from "./photos-context";

export function DayDetails({ day }: { day: ApiModelDay; page: ApiModelPage }) {
  const open = useOpenPhotos();
  return (
    <div data-model-day-open className="py-2 text-body text-[var(--text-secondary)]">
      {day.photos > 0 && (
        <Button size={32} onClick={() => open({ day: day.day, version: day.version })}>
          Open the {day.photos} photos
        </Button>
      )}
    </div>
  );
}
