"use client";

// The window of one change: the shelf before and after it on two sheets of paper, and under them, for the team, "is this
// alert right?". Opened from the number of alerts, it goes on to the next one after each answer.

import React, { useEffect, useRef, useState } from "react";
import type { ApiEventPhotos, ApiShelfEvent, ShelfVerdict } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeText, changeTime, confirmText, gapText, isAlert, levels } from "@/lib/changes";
import type { Box } from "@/lib/frame-geometry";
import { photoAhead } from "@/lib/photo-ahead";
import { PHOTO_DIFFERS, photosDiffer } from "@/lib/photo-days";
import { ANSWERS, askedBy, COMPARE_KEY, letterOf } from "@/lib/photo-keys";
import { readPhoto } from "@/lib/photo-store";
import { bucketIso } from "@/lib/time";
import { useJustShown } from "@/lib/use-just-shown";
import { useRead } from "@/lib/use-read";
import { oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { ChangesLoading } from "./AllChanges";
import { PhotoSheet, type PhotoSide } from "./PhotoSheet";

/** The key's letter on its button. It is drawn, not written: the button is still called "Right". A phone has no keys. */
const KEY =
  "after:ml-0.5 after:flex after:h-5 after:min-w-5 after:items-center after:justify-center after:rounded-[2px] after:border after:border-[var(--field)] after:text-note after:leading-none after:text-[var(--text-secondary)] after:content-[attr(data-key)] [@media(hover:none)]:after:hidden";

interface ContentProps {
  event: ApiShelfEvent;
  now: Date;
  team: boolean;
  /** The answer already given. */
  verdict: ShelfVerdict | undefined;
  /** Alerts of the last 14 days answered right or wrong, for the line under the buttons; undefined until read. */
  answered: number | undefined;
  loadPhotos: (storeId: string, eventKey: string) => Promise<ApiEventPhotos>;
  /** The alert after this one: its photos are read while this one is looked at. loadPhotos must then do nothing but
   * read, because it is called for an alert that is not open; what a failure means goes into onPhotosFailed. */
  next?: ApiShelfEvent | null;
  /** The photos of the alert on show could not be read. */
  onPhotosFailed?: (error: unknown, event: ApiShelfEvent) => void;
  /** Rejects when the answer was not saved. */
  onAnswer: (verdict: ShelfVerdict) => Promise<void>;
  ahead: ReturnType<typeof photoAhead<ApiEventPhotos>>;
}

interface ChangePhotosProps extends Omit<ContentProps, "event" | "ahead"> {
  /** null: every alert of the queue has its answer. */
  event: ApiShelfEvent | null;
  /** Walking through the alerts: back to the one answered before; null at the first. */
  onBack?: (() => void) | null;
  /** Alerts still waiting, for "Saved. 153 left." */
  left?: number;
  /** "1 of 95" when the window walks through the alerts to confirm. */
  place: string | null;
  /** Alerts older than the queue's: a page of them is on its way, or could not be read. null: there is none. */
  older: "reading" | "failed" | null;
  onRetryOlder: () => void;
  onClose: () => void;
}

export function ChangePhotos({ event, place, older, onRetryOlder, onClose, ...content }: ChangePhotosProps) {
  const [ahead] = useState(() => photoAhead<ApiEventPhotos>());
  if (!event && older) {
    return (
      <Dialog name="change-photos" size={680} title="Alerts to confirm" onClose={onClose}>
        {older === "failed" ? <LoadFailed what="The alerts" onRetry={onRetryOlder} /> : <ChangesLoading rows={3} />}
      </Dialog>
    );
  }
  if (!event) {
    return (
      <Dialog
        name="change-photos"
        title="All alerts are confirmed."
        onClose={onClose}
        footer={
          <Button block onClick={onClose}>
            Close
          </Button>
        }
      >
        {null}
      </Dialog>
    );
  }
  const gap = gapText(event);
  const level = levels(event);
  return (
    <Dialog
      name="change-photos"
      about={changeId(event)}
      size={1040}
      bar
      title={event.sku_name}
      note={
        <>
          {level && (
            <span className="font-semibold text-[var(--text-primary)]">
              {level.before}
              <span aria-hidden="true"> → </span>
              <span className="sr-only"> to </span>
              {level.after}
            </span>
          )}
          {level && " · "}
          {changeText(event)} · {changeTime(event, content.now)}
          {place && ` · ${place}`}
          {gap && <span className="block text-note text-[var(--text-muted)]">{gap}</span>}
        </>
      }
      onClose={onClose}
    >
      {/* keyed: the next alert starts clean inside the same window */}
      <Content key={changeId(event)} event={event} ahead={ahead} {...content} />
    </Dialog>
  );
}

function Content({ event, now, team, verdict, answered, loadPhotos, next, onPhotosFailed, onAnswer, ahead }: ContentProps) {
  const links = useRead(changeId(event), "", () =>
    ahead.take(changeId(event), () => loadPhotos(event.store_id, event.event_key)).catch((error: unknown) => {
      onPhotosFailed?.(error, event);
      throw error;
    })
  );
  const [large, setLarge] = useState<PhotoSide["title"] | null>(null);
  const [comparing, setComparing] = useState(false);
  const [saving, setSaving] = useState<ShelfVerdict | null>(null);
  const [notSaved, setNotSaved] = useState(false);
  const [tried, setTried] = useState<ShelfVerdict | null>(null); // stays pressed when it could not be saved

  const photos = links.data;
  const before = usePhoto(photos?.before_url, links.at);
  const after = usePhoto(photos?.after_url, links.at);
  const both = typeof before === "object" && typeof after === "object";
  // A photo that is no longer kept is said so; one that did not load is neither, and only the mouse may answer then.
  const seen = Boolean(photos) && (photos?.before_url == null || typeof before === "object") && (photos?.after_url == null || typeof after === "object");
  const settled = seen || (Boolean(photos) && (photos?.before_url == null || before !== "loading") && (photos?.after_url == null || after !== "loading"));
  const justShown = useJustShown(settled); // the answers open with the photos

  // Both photos are cut to where the product is in either, so they show the same part of the shelf.
  const boxes = { before: photos?.before_boxes ?? [], after: photos?.after_boxes ?? [] };
  const focus: Box[] = [...boxes.before, ...boxes.after];
  const level = levels(event);
  const sides: [PhotoSide, PhotoSide] = [
    { title: "Before", words: "Before", url: photos && photos.before_url, boxes: boxes.before, gone: level?.before === 0 ? boxes.after : [] },
    { title: "After", words: `After ${changeTime(event, now)}`, url: photos && photos.after_url, boxes: boxes.after, gone: level?.after === 0 ? boxes.before : [] },
  ];
  const opened = sides.find((s) => s.title === large);
  const asks = team && isAlert(event);

  const sending = useRef(false);
  const answer = async (v: ShelfVerdict) => {
    if (sending.current || justShown()) return; // the second half of a double click on the alert before
    sending.current = true;
    setSaving(v);
    setTried(v);
    setNotSaved(false);
    try {
      await onAnswer(v);
      setTried(null);
    } catch {
      setNotSaved(true);
    }
    setSaving(null);
    sending.current = false;
  };

  const onKey = useRef<(e: KeyboardEvent) => void>(() => {});
  useEffect(() => {
    onKey.current = (e) => {
      const at = e.target instanceof Element ? e.target : null;
      const asked = askedBy(e, e.isComposing || Boolean(at?.closest("input, textarea, select, [contenteditable]")));
      if (!asked || large) return;
      if (asked === "compare") setComparing(both);
      else if (asks && seen) void answer(asked);
    };
  });
  useEffect(() => {
    const down = (e: KeyboardEvent) => onKey.current(e);
    const up = (e: KeyboardEvent) => letterOf(e) === COMPARE_KEY && setComparing(false);
    const off = () => setComparing(false); // the key can be let go in another window
    document.addEventListener("keydown", down);
    document.addEventListener("keyup", up);
    window.addEventListener("blur", off);
    return () => {
      document.removeEventListener("keydown", down);
      document.removeEventListener("keyup", up);
      window.removeEventListener("blur", off);
    };
  }, []);

  // Once these photos are here, those of the next alert are read, so they are there as soon as this one is answered.
  const nextLoad = useRef(loadPhotos);
  useEffect(() => {
    nextLoad.current = loadPhotos;
  });
  const [nextStore, nextKey] = [next?.store_id, next?.event_key];
  useEffect(() => {
    if (!settled || !nextStore || !nextKey) return;
    ahead.ahead(changeId({ store_id: nextStore, event_key: nextKey }), () => nextLoad.current(nextStore, nextKey)).then(
      (p) => [p.before_url, p.after_url].forEach((url) => url && readPhoto(url).catch(() => {})),
      () => {} // said when its turn comes
    );
  }, [ahead, settled, nextStore, nextKey]);

  const hold = {
    onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => {
      if (e.button !== 0) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      setComparing(true);
    },
    onPointerUp: () => setComparing(false),
    onPointerCancel: () => setComparing(false),
    onLostPointerCapture: () => setComparing(false),
    onContextMenu: (e: React.MouseEvent) => e.preventDefault(), // a finger that stays asks for a menu
  };

  return (
    <div className={both || asks ? "" : "pb-5"}>
      {links.failed ? (
        <LoadFailed what="The photos" onRetry={links.reload} busy={links.busy} />
      ) : (
        <div className="grid gap-x-4 gap-y-2.5 sm:grid-cols-2">
          {sides.map((side, i) => (
            <PhotoSheet
              key={side.title}
              side={side}
              linkAt={links.at}
              product={event.sku_name}
              focus={focus}
              over={comparing && i === 0 ? sides[1] : null}
              away={comparing && i === 1}
              empty={sides.every((s) => s.url === null)}
              onOpen={() => setLarge(side.title)}
              onRetry={links.reload}
              busy={links.busy}
            />
          ))}
        </div>
      )}
      {photosDiffer(event, photos) && (
        <p data-photo-differs className="mt-2.5 text-body max-sm:text-note text-[var(--text-secondary)]">
          {PHOTO_DIFFERS}
        </p>
      )}

      {(both || asks) && (
        <div className="sticky bottom-0 z-20 -mx-4 mt-3 border-t-[1.5px] border-[var(--steel)] bg-[var(--surface-elevated)] px-4 py-3 sm:-mx-5 sm:px-5">
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2.5">
            {both && (
              <Button
                data-key={COMPARE_KEY}
                aria-keyshortcuts={COMPARE_KEY}
                aria-pressed={comparing}
                title="Hold it, or the key C: the photo after lies over the one before"
                className={`touch-none select-none aria-pressed:bg-[var(--surface-pill-hover)] ${KEY}`}
                {...hold}
              >
                Hold to compare
              </Button>
            )}
            {asks && (
              <div role="group" aria-labelledby="alert-question" className="ml-auto flex items-center gap-x-4 max-sm:contents">
                <p id="alert-question" className="text-body font-semibold max-sm:order-first">
                  Is this alert right?
                </p>
                <div className="grid grid-cols-3 gap-2 max-sm:w-full sm:w-[360px]">
                  {ANSWERS.map((a) => (
                    <Button
                      key={a.id}
                      block
                      aria-label={a.label}
                      aria-keyshortcuts={a.key}
                      data-key={a.key}
                      aria-pressed={(tried ?? verdict) === a.id}
                      busy={saving === a.id}
                      disabled={!settled || saving !== null}
                      onClick={() => void answer(a.id)}
                      className={`aria-pressed:border-[var(--text-primary)] aria-pressed:bg-[var(--surface-pill-hover)] ${KEY}`}
                    >
                      {a.label}
                    </Button>
                  ))}
                </div>
              </div>
            )}
          </div>
          {asks && notSaved && (
            <p role="alert" className="mt-2 text-body text-[var(--danger-text)] sm:text-right">
              Not saved. Try again.
            </p>
          )}
          {asks && answered !== undefined && <p className="mt-2 text-note text-[var(--text-muted)] sm:text-right">{confirmText(answered)}</p>}
        </div>
      )}

      {opened?.url && (
        <FrameView
          url={opened.url}
          title={`${event.sku_name} · ${opened.title}`}
          // the time of the earlier photo is not known
          takenAt={opened.title === "After" ? bucketIso(event.at) : null}
          now={now}
          facesBlurred={0}
          layers={oneLayer(event.sku_name, opened.boxes)}
          onClose={() => setLarge(null)}
          onRetry={links.reload}
        />
      )}
    </div>
  );
}
