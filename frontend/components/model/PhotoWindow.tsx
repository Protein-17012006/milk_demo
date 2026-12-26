"use client";

// The photo window (3.8): the photos behind a number, a group or a day, place by place.

import React, { useLayoutEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { usePhoto } from "@/components/common/BoxedPhoto";
import { Button, IconButton } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import type { ApiModelPage, ApiModelPhotos } from "@/lib/api-types";
import { photosQuery, versionName, type PhotoFilter, type PhotosQuery } from "@/lib/model-page";
import { cropRegion, inCrop, markText, type Mark } from "@/lib/model-picture";
import {
  answerKey, buildRows, expectedNumbers, firstShot, footText, keptAnswers, placesIn, rowText, shortfallText, showsPhotos,
  startAt, stepRow, unitsIn, windowTitle,
} from "@/lib/model-places";
import { useRead } from "@/lib/use-read";
import { dayText } from "@/lib/time";
import { MarkedPhoto } from "./MarkedPhoto";
import { MarkLegend } from "./MarkLegend";
import { NoData } from "./NoData";
import { PlaceList } from "./PlaceList";
import { PlaceStrip } from "./PlaceStrip";

interface PhotoWindowProps {
  filter: PhotoFilter;
  page: ApiModelPage;
  load: (query: PhotosQuery) => Promise<ApiModelPhotos>;
  onClose: () => void;
}

/** The answers already read, kept while the page that reads them lives: a window opened again shows at once. */
const answers = new WeakMap<PhotoWindowProps["load"], ReturnType<typeof keptAnswers<ApiModelPhotos>>>();

function answersOf(load: PhotoWindowProps["load"]) {
  const kept = answers.get(load) ?? keptAnswers<ApiModelPhotos>();
  answers.set(load, kept);
  return kept;
}

/** The cut around the shelf: at least this wide in frame pixels, and of this shape. */
const CUT = { size: 520, ratio: 0.95 };

const PHONE = "(max-width: 767px)";

export function PhotoWindow({ filter, page, load, onClose }: PhotoWindowProps) {
  const query = photosQuery(filter, page);
  const key = answerKey(query, page);
  const kept = answersOf(load);
  const read = useRead(key, "", async () => {
    const held = kept.get(key);
    if (held) return held;
    const got = await load(query);
    kept.put(key, got);
    return got;
  });
  // while the window asks anew (the page's numbers moved), what it showed stays, with the numbers and the version of then
  const asked = { data: kept.get(key) ?? read.data, version: query.version, expected: expectedNumbers(filter, query.version, page) };
  const [held, setHeld] = useState(asked);
  if (asked.data && asked.data !== held.data) setHeld(asked);
  const { data, version, expected } = asked.data || !held.data ? asked : held;

  const names = page.sku_names;
  const among = Object.keys(names);
  const rows = data ? buildRows(data.photos, filter) : [];

  const [chosen, setChosen] = useState<{ row: string; photo: string | null } | null>(null);
  const [whole, setWhole] = useState(false);
  const [said, setSaid] = useState("");

  const start = startAt(rows, filter.start);
  const at = chosen ? Math.max(rows.findIndex((r) => r.key === chosen.row), 0) : start.row;
  const row = rows.length ? rows[at] : null;
  let current = start.shot;
  if (row && chosen) {
    const found = row.shots.findIndex((s) => s.photo.id === chosen.photo);
    current = found >= 0 ? found : firstShot(row);
  }
  const shot = row ? row.shots[current] : null;
  const photo = shot?.photo ?? null;

  const marks: Mark[] = photo
    ? [...photo.marks, ...photo.not_judged.map(([x, y]) => ({ x, y, result: "not_judged" as const }))]
    : [];
  // one cut for every photo of the answer, so that the shelf does not jump from one to the next
  const around = whole || !data ? undefined : data.photos.flatMap((p) => p.marks);
  const loaded = usePhoto(photo?.url ?? null);
  const picked = shot?.mark ? marks.indexOf(shot.mark) : -1;
  const ring = (() => {
    if (picked < 0 || loaded === "loading" || loaded === "failed") return null;
    const cut = cropRegion(around, loaded, CUT);
    const mark = marks[picked];
    return inCrop(mark, cut) ? { left: `${((mark.x - cut.x) / cut.w) * 100}%`, top: `${((mark.y - cut.y) / cut.h) * 100}%` } : null;
  })();

  const content = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);

  const select = (index: number) => {
    const next = rows[index];
    setChosen({ row: next.key, photo: next.shots[firstShot(next)].photo.id });
    setSaid(rowText(next, filter, names, among));
    // on a phone the list stands under the photo: the photo comes back into sight
    if (window.matchMedia(PHONE).matches) {
      const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      content.current?.parentElement?.scrollTo({ top: 0, behavior: smooth ? "smooth" : "auto" });
    }
  };

  const press = (index: number) => {
    const mark = photo?.marks[index];
    const to = mark ? rows.findIndex((r) => r.key === mark.place) : -1;
    if (to >= 0 && photo) {
      setChosen({ row: rows[to].key, photo: photo.id });
      setSaid(rowText(rows[to], filter, names, among));
    } else setSaid(`${markText(marks[index], names)}. Not in this list.`);
  };

  // the selected line of the list stays in sight where the list scrolls on its own
  useLayoutEffect(() => {
    const box = list.current;
    const line = box?.querySelector("[aria-current]");
    if (!box || !line || window.matchMedia(PHONE).matches) return;
    const [outer, inner] = [box.getBoundingClientRect(), line.getBoundingClientRect()];
    if (inner.top < outer.top) box.scrollTop -= outer.top - inner.top;
    else if (inner.bottom > outer.bottom) box.scrollTop += inner.bottom - outer.bottom;
  }, [row?.key]);

  // a button that had the focus and was taken away (another day's strip, a photo on its way) leaves it to the list
  const focused = useRef<Element | null>(null);
  useLayoutEffect(() => {
    if (!focused.current || focused.current.isConnected) return;
    focused.current = null;
    const next = content.current?.querySelector<HTMLElement>("[aria-current], [data-model-strip] [aria-pressed=true]");
    next?.focus({ preventScroll: true });
  });

  const byPhoto = showsPhotos(filter);
  const shown = { units: unitsIn(rows), places: placesIn(rows), photos: data?.photos.length ?? 0 };
  const atPlaces = byPhoto ? undefined : { shown: shown.places, expected: expected.places };
  const short = data ? shortfallText(byPhoto ? shown.photos : shown.units, byPhoto ? expected.photos : expected.units, atPlaces) : null;
  const places = shown.places;
  const counter = !row ? "" : row.lone ? `Photo ${at - places + 1} of ${rows.length - places}` : `Place ${at + 1} of ${places}`;
  const step = (by: -1 | 1) => rows.length && select(stepRow(at, by, rows.length));
  const stale = !asked.data && data && read.failed && <LoadFailed what="The newest photos" onRetry={read.reload} busy={read.busy} />;

  return (
    <Dialog
      title={<span data-model-photos-title>{data ? windowTitle(filter, shown, expected, names, among) : "Photos"}</span>}
      note={version && version !== page.live_version ? versionName(version, page) : undefined}
      size={1040}
      height="h-[calc(100dvh-16px)] md:h-[min(744px,92dvh)]"
      name="model-photos"
      marks={{ "data-model-photos": true }}
      said={said}
      onClose={onClose}
      onKeyDown={(e) => {
        if ((e.key !== "ArrowLeft" && e.key !== "ArrowRight") || e.altKey || e.ctrlKey || e.metaKey) return;
        e.preventDefault();
        step(e.key === "ArrowLeft" ? -1 : 1);
      }}
      footer={
        photo && (
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1" onFocus={(e) => (focused.current = e.target)}>
            <p className="text-note text-[var(--text-muted)]">{footText(photo)}</p>
            <div className="ml-auto flex items-center gap-2">
              <IconButton label="Previous place" icon={ChevronLeft} onClick={() => step(-1)} />
              <span className="text-note tabular-nums text-[var(--text-secondary)]">{counter}</span>
              <IconButton label="Next place" icon={ChevronRight} onClick={() => step(1)} />
            </div>
          </div>
        )
      }
    >
      <div ref={content} className="md:h-full" onFocus={(e) => (focused.current = e.target)}>
        {!data ? (
          read.failed ? (
            <LoadFailed what="The photos" onRetry={read.reload} busy={read.busy} />
          ) : (
            <Skeleton className="h-[260px] w-full" />
          )
        ) : !row || !photo ? (
          <div className="flex flex-col gap-3">
            {stale}
            {short && <p className="text-body text-[var(--text-secondary)]">{short}</p>}
            <NoData>{byPhoto ? "No photos to show here." : "No marked units here."}</NoData>
          </div>
        ) : (
          <div className="flex flex-col gap-3 md:grid md:h-full md:grid-cols-[auto_minmax(0,1fr)] md:grid-rows-[minmax(0,1fr)] md:gap-4">
            {/* as wide as the window's height allows for the cut; the whole frame is wider than it is high */}
            <div className={`min-w-0 md:overflow-y-auto ${whole ? "md:w-[600px] md:max-w-[58vw]" : "md:w-[calc((min(744px,92dvh)-184px)*0.95)] md:max-w-[52vw]"}`}>
              <div className="relative">
                <MarkedPhoto
                  url={photo.url}
                  alt={`Photo of the shelf, ${photo.taken_at.slice(11, 16)}, ${dayText(photo.day)}`}
                  marks={marks}
                  around={around}
                  {...CUT}
                  names={names}
                  picked={picked < 0 ? null : picked}
                  onPick={(index) => press(index)}
                />
                {ring && (
                  <span
                    aria-hidden="true"
                    data-model-current
                    className="pointer-events-none absolute h-8 w-8 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white shadow-[0_0_0_1px_rgba(0,0,0,0.6)]"
                    style={ring}
                  />
                )}
              </div>
              {loaded === "failed" && (
                <Button
                  size={32}
                  className="mt-1.5"
                  onClick={() => {
                    // its link may have grown old: the answer is asked for again
                    kept.drop(key);
                    read.reload();
                  }}
                >
                  Try again
                </Button>
              )}
              {!row.lone && <PlaceStrip place={row.key} shots={row.shots} current={current} onPick={(i) => setChosen({ row: row.key, photo: row.shots[i].photo.id })} />}
            </div>
            <div className="flex min-h-0 min-w-0 flex-col gap-2">
              {stale}
              <MarkLegend marks={marks} url={photo.url} around={around} {...CUT} missedMarked={photo.missed_marked} />
              <div className="flex flex-wrap items-center gap-x-3 border-b border-[var(--border-subtle)] pb-2">
                <Button kind="quiet" size={32} aria-pressed={whole} onClick={() => setWhole((w) => !w)}>
                  {whole ? "Shelf only" : "Whole photo"}
                </Button>
                {short && <p className="text-note text-[var(--text-secondary)]">{short}</p>}
              </div>
              <div ref={list} className="min-h-0 md:flex-1 md:overflow-y-auto">
                <PlaceList
                  places={rows.map((r) => ({ key: r.key, title: rowText(r, filter, names, among) }))}
                  selected={row.key}
                  onSelect={(chosenKey) => select(rows.findIndex((r) => r.key === chosenKey))}
                />
              </div>
            </div>
          </div>
        )}
      </div>
    </Dialog>
  );
}
