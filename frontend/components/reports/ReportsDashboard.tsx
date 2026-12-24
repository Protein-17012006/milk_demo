"use client";

// The Dashboard: the shelf first, what changed beside it, and under both how the period went. The shelf follows the
// newest reading only; the period and category choose the rest (spec 2026-12-23, 4.2).

import React, { useMemo, useState } from "react";
import { Camera } from "lucide-react";
import { createApiClient, type ApiShelfFrame } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryOptionsFrom } from "@/lib/category-ui";
import { DEFAULT_DAYS } from "@/lib/over-time";
import { readStamp } from "@/lib/read-turn";
import { readingOf } from "@/lib/reading-line";
import { shelfSize } from "@/lib/shelf-bay";
import { firstRows, frameLegend, noneRated, shelfNowRows } from "@/lib/shelf-now";
import { unitPicture } from "@/lib/unit-picture";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { useShelf } from "@/lib/use-shelf";
import { ExportCsvButton } from "@/components/common/ExportCsvButton";
import { FrameView } from "@/components/common/FrameView";
import { ReadingLine } from "@/components/common/ReadingLine";
import { Button } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { HowNumbersAreMade } from "./HowNumbersAreMade";
import { OverTime } from "./OverTime";
import type { Pointed } from "./pointing";
import { FIRST_ROWS, Shelf } from "./Shelf";
import { SQUARE } from "./ShelfParts";
import { Thread } from "./Thread";
import { WhatChanged } from "./WhatChanged";

// A signed photo link lives 15 minutes: a product list older than this is read again before the photo opens.
const PHOTO_LINK_FRESH_MS = 600_000;

// One scale for every unit on the page, in pixels for a millimetre: a can is 72 px tall, 48 where the plan is long and
// 56 on a phone. A bay has room for 8 cans; a row is as high as a can.
const SCALE = {
  roomy: "[--mm:0.244px] md:[--mm:0.313px]",
  close: "[--mm:0.209px]",
};
const ROOM = "[--bay:calc(8*76*var(--mm)+21px)] [--row:calc(230*var(--mm)+10px)]";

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

  const [allRows, setAllRows] = useState(false);
  const [hovered, setHovered] = useState<Pointed | null>(null);
  const [called, setCalled] = useState<Pointed | null>(null);
  const pointed = hovered ?? called;

  const data = shelf.data;
  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const rows = useMemo(() => (data ? shelfNowRows(data.items) : null), [data]);
  const pictures = useMemo(() => new Map(data?.items.map((p) => [p.sku_id, unitPicture(p)])), [data]);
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
      action={
        <span className="[&>div>button]:rounded-[3px]!">
          <ExportCsvButton kind="capture-log" lastReading={data ? (reading?.at ?? null) : undefined} request={api.exportCsvLink} />
        </span>
      }
    >
      {photoFailed && <LoadFailed what="The photo" onRetry={() => void openPhoto()} className="rounded-none!" />}
      <div
        className={`relative grid grid-cols-1 gap-x-12 gap-y-9 xl:grid-cols-[minmax(0,1fr)_404px] ${SCALE[shelfSize(rows?.length ?? 0)]} ${ROOM}`}
        onKeyDown={(e) => e.key === "Escape" && setCalled(null)}
      >
        <Shelf
          rows={rows}
          old={reading?.old ?? false}
          now={now}
          failed={shelf.failed && !data}
          busy={shelf.busy}
          onRetry={() => void shelf.reload()}
          action={
            frameOf(data) && (
              <Button size={32} icon={Camera} busy={photoBusy} data-shelf-photo onClick={() => void openPhoto()} className={SQUARE}>
                Shelf photo
              </Button>
            )
          }
          all={allRows}
          onAll={() => setAllRows(true)}
          pointed={pointed}
          onPoint={setHovered}
          called={called?.sku ?? null}
        />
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
          bays={rows ?? []}
          old={reading?.old ?? false}
          pictures={pictures}
          unratedSaid={noneRated(rows ?? [])}
          pointed={pointed}
          onPoint={setHovered}
          called={called}
          onCall={(to) => {
            setCalled(to);
            if (to) setAllRows((all) => all || !firstRows(rows ?? [], FIRST_ROWS).some((r) => r.skuId === to.sku));
          }}
        />
        <Thread pointed={pointed} />
      </div>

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
