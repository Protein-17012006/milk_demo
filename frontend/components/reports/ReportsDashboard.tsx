"use client";

// The Dashboard: the shelf first, what changed beside it, and under both how the period went. The shelf follows the
// newest reading only; the period, the category and a day chosen in the day book choose the rest (spec 2026-12-23, 4.2).

import React, { useCallback, useMemo, useRef, useState } from "react";
import { Camera } from "lucide-react";
import { createApiClient, type ApiShelfFrame } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryOptionsFrom } from "@/lib/category-ui";
import { changesBySlot, changeSlot, readingSlot, stripSlots } from "@/lib/day-strip";
import { CHANGES_ID } from "@/lib/links";
import { DEFAULT_DAYS, type PeriodTab } from "@/lib/over-time";
import { readStamp } from "@/lib/read-turn";
import { readingOf } from "@/lib/reading-line";
import { bayWidth, shelfSize } from "@/lib/shelf-bay";
import { firstBays, frameLegend, shelfNowRows } from "@/lib/shelf-now";
import { trendRows } from "@/lib/trend-rows";
import { unitPicture } from "@/lib/unit-picture";
import { useChanges } from "@/lib/use-changes";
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
import { useFadeOnChange, useSteadyPlace } from "./news";
import type { Pointed } from "./pointing";
import { Shelf } from "./Shelf";
import { FLAT, SQUARE } from "./ShelfParts";
import { Thread } from "./Thread";
import { WhatChanged } from "./WhatChanged";

// A signed photo link lives 15 minutes: a product list older than this is read again before the photo opens.
const PHOTO_LINK_FRESH_MS = 600_000;

// One scale for every unit on the shelf, in pixels for a millimetre: a can is 80 px tall, 48 where the plan is long and 56
// on a phone (36 there for a long plan). A row is as high as a can, whatever stands in it, so nothing moves when a product
// runs out; on a phone that is the part under the name.
const SCALE = {
  roomy: "[--mm:0.244px] [--over:7px] md:[--mm:0.348px] [--row:calc(230*var(--mm)+5px)]",
  close: "[--mm:0.157px] [--over:4px] [--gap:20px] [--flat:32px] [--tag:28px] [--digits:18px] md:[--mm:0.209px] md:[--gap:999px] md:[--flat:auto] [--row:calc(230*var(--mm)+4px)]",
};
// 5 cans side by side, or 8 where a product has more than 5
const WIDTH = { narrow: "md:[--bay:calc(5*76*var(--mm)+28px)]", wide: "md:[--bay:calc(8*76*var(--mm)+23px)]" };
const ROOM = "[--bay:calc(8*76*var(--mm)+21px)]";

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

  const [tab, setTab] = useState<PeriodTab>("osa");
  /** The place of the day book somebody chose: a day, or an hour of today. */
  const [pickedKey, setPickedKey] = useState<string | null>(null);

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

  const trend = useRead(isApproved ? `${tab}|${days}|${category}` : null, stamp, () => api.getTrends(tab, { days, category: category || undefined }));

  const slots = useMemo(() => stripSlots(days, now), [days, now]);
  const picked = slots.find((s) => s.key === pickedKey) ?? null;
  const values = useMemo(() => {
    if (!trend.data) return undefined;
    const rows = trendRows(trend.data.points, tab === "osa" ? "%" : undefined);
    const at = new Map(trend.data.points.map((p, i) => [p.t, rows[i].value]));
    return slots.map((s) => at.get(s.key) ?? null);
  }, [trend.data, slots, tab]);
  // Which places were measured is the same for the four figures: known from any of them while the next is on its way.
  const [known, setKnown] = useState<{ of: string; points: typeof trend.data } | null>(null);
  if (trend.data && known?.points !== trend.data) setKnown({ of: `${days}|${category}`, points: trend.data });
  const lastSlot = reading?.at ? readingSlot(reading.at, days) : null;
  const measured = (key: string): boolean | undefined => {
    if (key === lastSlot) return true; // the book of a day follows its last reading by a few minutes
    const points = known?.of === `${days}|${category}` ? known.points?.points : undefined;
    return points && points.some((p) => p.t === key && p.value !== null);
  };

  const changes = useChanges(api, { approved: isApproved, days, category, stamp, upTo: picked?.key ?? null });
  const bySlot = useMemo(() => changesBySlot(changes.items ?? [], days), [changes.items, days]);
  const sku = pointed?.sku;
  const marked = useMemo(() => new Set(sku ? (changes.items ?? []).filter((c) => c.sku_id === sku).map((c) => changeSlot(c.at, days)) : []), [changes.items, sku, days]);
  // No reading in the whole period, and in no shorter one either: the page needs no column for changes.
  const brief = data !== null && days > 1 && !slots.some((s) => s.key === lastSlot) && !(reading?.at && stripSlots(DEFAULT_DAYS, now).some((s) => s.key === reading.at?.slice(0, 10)));

  const line = useFadeOnChange<HTMLDivElement>(reading?.at ?? null);
  const [book, hold] = useSteadyPlace<HTMLDivElement>(pickedKey);
  // While a day is chosen the shelf and the changes keep the height they had together, so the day book under them stays put.
  const upper = useRef<HTMLDivElement>(null);
  const [floor, setFloor] = useState<number | null>(null);
  const pick = useCallback((key: string | null) => {
    const height = upper.current?.offsetHeight ?? null;
    setFloor((was) => (key === null ? null : (was ?? height)));
    setPickedKey(key);
    setCalled(null);
  }, []);
  const showChanges = () => document.getElementById(CHANGES_ID)?.scrollIntoView({ block: "start" });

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
      line={shelf.failed && !data ? undefined : <div ref={line}><ReadingLine reading={reading} /></div>}
      action={
        <span className="[&>div>button]:rounded-[3px]!">
          <ExportCsvButton kind="capture-log" lastReading={data ? (reading?.at ?? null) : undefined} request={api.exportCsvLink} />
        </span>
      }
    >
      {photoFailed && <LoadFailed what="The photo" onRetry={() => void openPhoto()} className={FLAT} />}
      <div
        ref={upper}
        style={floor === null ? undefined : ({ "--floor": `${floor}px` } as React.CSSProperties)}
        className={`relative -mt-1.5 grid content-start xl:min-h-[var(--floor,0px)] grid-cols-1 gap-x-10 gap-y-8 ${brief ? "" : "xl:grid-cols-[minmax(0,1fr)_388px]"} ${ROOM} ${WIDTH[bayWidth((rows ?? []).map((r) => r.units))]} ${SCALE[shelfSize(rows?.length ?? 0)]}`}
        onKeyDown={(e) => e.key === "Escape" && setCalled(null)}
      >
        <Shelf
          rows={rows}
          readAt={reading?.at ?? null}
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
          onAll={setAllRows}
          pointed={pointed}
          onPoint={setHovered}
          called={called?.sku ?? null}
          changes={changes.every}
          onDay={(day) => {
            if (days === 1) setDays(DEFAULT_DAYS);
            pick(day);
            window.setTimeout(showChanges);
          }}
        />
        <WhatChanged
          api={api}
          approved={isApproved}
          team={team}
          days={days}
          category={category}
          stamp={stamp}
          changes={changes}
          slots={slots}
          bySlot={bySlot}
          picked={picked}
          onPick={pick}
          measured={measured}
          brief={brief}
          now={now}
          kpi={kpi.data ?? null}
          lastReading={reading?.at ?? null}
          onAnswered={kpi.reload}
          bays={rows ?? []}
          old={reading?.old ?? false}
          pictures={pictures}
          pointed={pointed}
          onPoint={setHovered}
          called={called}
          onCall={(to) => {
            setCalled(to);
            if (to) setAllRows((all) => all || !firstBays(rows ?? [], shelfSize(rows?.length ?? 0) === "close").some((r) => r.skuId === to.sku));
          }}
        />
        <Thread />
      </div>

      <div ref={book}>
        <OverTime
          days={days}
          onDays={(d) => {
            setDays(d);
            pick(null);
          }}
          category={category}
          onCategory={setCategory}
          categories={categories}
          tab={tab}
          onTab={setTab}
          kpi={kpi}
          trend={trend}
          slots={slots}
          values={values}
          picked={picked}
          onPick={(key) => {
            hold();
            pick(key);
          }}
          marked={marked}
          onShow={showChanges}
          brief={brief}
          lastReading={reading?.at ?? null}
          now={now}
        />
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
