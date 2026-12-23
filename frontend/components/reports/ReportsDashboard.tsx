"use client";

// The Dashboard: what is on the shelf, what it lacks, and how the period went. The shelf card follows the newest
// reading only; the period and category choose what is under it (spec 2026-12-23, 4.2).

import React, { useMemo, useState } from "react";
import { Camera } from "lucide-react";
import { createApiClient, type ApiShelfFrame } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryOptionsFrom } from "@/lib/category-ui";
import { DEFAULT_DAYS } from "@/lib/over-time";
import { readStamp } from "@/lib/read-turn";
import { readingOf } from "@/lib/reading-line";
import { frameLegend, shelfNowRows } from "@/lib/shelf-now";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { useShelf } from "@/lib/use-shelf";
import { ExportCsvButton } from "@/components/common/ExportCsvButton";
import { FrameView } from "@/components/common/FrameView";
import { ReadingLine } from "@/components/common/ReadingLine";
import { ShelfCard } from "@/components/common/ShelfCard";
import { Button } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { HowNumbersAreMade } from "./HowNumbersAreMade";
import { OverTime } from "./OverTime";
import { WhatChanged } from "./WhatChanged";

// A signed photo link lives 15 minutes: a product list older than this is read again before the photo opens.
const PHOTO_LINK_FRESH_MS = 600_000;

export function ReportsDashboard() {
  const { isApproved, getIdToken, user } = useAuth();
  const team = (user?.groups ?? []).some((g) => g === "team_admin" || g === "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const shelf = useShelf();
  const now = useNow();
  const [days, setDays] = useState(DEFAULT_DAYS);
  const [category, setCategory] = useState("");
  const [photo, setPhoto] = useState<ApiShelfFrame | null>(null);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [photoFailed, setPhotoFailed] = useState(false);

  const data = shelf.data;
  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const rows = useMemo(() => (data ? shelfNowRows(data.items) : null), [data]);
  const categories = useMemo(() => categoryOptionsFrom(data?.items.map((p) => p.category) ?? []).slice(1), [data]);

  // Everything under the shelf card is read again when the shelf has a reading newer than the one the page opened
  // with; the shelf's first answer does not move the stamp, so opening the page reads each thing once.
  const [firstReading, setFirstReading] = useState<string | null>(null);
  if (reading && firstReading === null) setFirstReading(reading.at ?? "");
  const stamp = readStamp(reading?.at && firstReading !== null && reading.at !== firstReading ? reading.at : "", now);

  const kpi = useRead(isApproved ? `${days}|${category}` : null, stamp, () => api.getKpi({ days, category: category || undefined }));

  const frameOf = (d: typeof data) => d?.frames?.find((f) => f.frame_presigned_url) ?? null;
  const openPhoto = async () => {
    setPhotoFailed(false);
    let latest = data;
    if (Date.now() - shelf.loadedAt > PHOTO_LINK_FRESH_MS) {
      setPhotoBusy(true);
      latest = await shelf.reload();
      setPhotoBusy(false);
      if (!latest) return setPhotoFailed(true);
    }
    setPhoto(frameOf(latest));
  };

  return (
    <Page
      title="Dashboard"
      // a list that could not be read has no time to say; the shelf card says it failed
      line={shelf.failed && !data ? undefined : <ReadingLine reading={reading} />}
      action={<ExportCsvButton kind="capture-log" lastReading={data ? (reading?.at ?? null) : undefined} request={api.exportCsvLink} />}
    >
      {photoFailed && <LoadFailed what="The photo" onRetry={() => void openPhoto()} />}
      <ShelfCard
        rows={rows}
        show="all"
        old={reading?.old ?? false}
        now={now}
        failed={shelf.failed && !data}
        busy={shelf.busy}
        onRetry={() => void shelf.reload()}
        action={
          frameOf(data) && (
            <Button size={32} icon={Camera} busy={photoBusy} data-shelf-photo onClick={() => void openPhoto()}>
              Shelf photo
            </Button>
          )
        }
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <OverTime
          api={api}
          approved={isApproved}
          days={days}
          onDays={setDays}
          category={category}
          onCategory={setCategory}
          categories={categories}
          kpi={kpi}
          stamp={stamp}
          lastReading={reading?.at ?? null}
          now={now}
        />
        <div className="min-w-0 xl:col-span-4">
          <WhatChanged
            api={api}
            approved={isApproved}
            team={team}
            days={days}
            category={category}
            stamp={stamp}
            now={now}
            kpi={kpi.data ?? null}
            lastReading={reading?.at ?? null}
            onAnswered={kpi.reload}
          />
        </div>
      </div>

      <HowNumbersAreMade />

      {photo?.frame_presigned_url && (
        <FrameView
          url={photo.frame_presigned_url}
          title="Shelf photo"
          takenAt={photo.capture_timestamp}
          now={now}
          facesBlurred={photo.faces_blurred}
          layers={frameLegend(photo.products)}
          legend
          onClose={() => setPhoto(null)}
          // only while the window is still open: it may have been closed during the read
          onRetry={() => void shelf.reload().then((latest) => latest && setPhoto((open) => open && frameOf(latest)))}
        />
      )}
    </Page>
  );
}
