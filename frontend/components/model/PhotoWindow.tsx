"use client";

// The photo window (3.8): the photos behind a number, a group or a day, place by place.

import React from "react";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import type { ApiModelPage, ApiModelPhotos } from "@/lib/api-types";
import { photosQuery, type PhotoFilter, type PhotosQuery } from "@/lib/model-page";
import { useRead } from "@/lib/use-read";
import { PlaceList } from "./PlaceList";

interface PhotoWindowProps {
  filter: PhotoFilter;
  page: ApiModelPage;
  load: (query: PhotosQuery) => Promise<ApiModelPhotos>;
  onClose: () => void;
}

export function PhotoWindow({ filter, page, load, onClose }: PhotoWindowProps) {
  const query = photosQuery(filter, page);
  const read = useRead(Object.values(query).join("|"), "", () => load(query));
  return (
    <Dialog title={<span data-model-photos-title>Photos</span>} size={1040} onClose={onClose} name="model-photos">
      <div data-model-photos>
        {read.data ? (
          <PlaceList places={read.data.photos.map((p) => ({ key: p.id, title: p.id }))} selected={null} onSelect={() => undefined} />
        ) : read.failed ? (
          <LoadFailed what="The photos" onRetry={read.reload} busy={read.busy} />
        ) : (
          <Skeleton className="h-[260px] w-full" />
        )}
      </div>
    </Dialog>
  );
}
