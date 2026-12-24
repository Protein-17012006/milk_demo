"use client";

// The window of one change: the shelf before and after it on two sheets of paper, the number the page counted, and for the
// team "is this alert right?". Opened from the number of alerts, it goes on to the next one after each answer, says how
// many are left, and Back returns to the one just answered.

import React, { useEffect, useRef, useState } from "react";
import type { ApiEventPhotos, ApiShelfEvent, ShelfVerdict } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeTitle, gapTexts } from "@/lib/change-words";
import { changeTime, confirmText, isAlert, levels } from "@/lib/changes";
import type { Box } from "@/lib/frame-geometry";
import { photoAhead } from "@/lib/photo-ahead";
import { countedText, photoTimes } from "@/lib/photo-days";
import { COMPARE_KEY } from "@/lib/photo-keys";
import { readPhoto } from "@/lib/photo-store";
import { savedText } from "@/lib/reading-answer";
import { bucketIso } from "@/lib/time";
import { useJustShown } from "@/lib/use-just-shown";
import { useRead } from "@/lib/use-read";
import { useShelfRows } from "@/lib/use-shelf";
import { AnswerBar, Answers, KEY, PRESSED, useAnswerKeys } from "@/components/common/AnswerBar";
import { oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { Button } from "@/components/ui/Button";
import { Dialog, focusTitle } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { ChangesLoading } from "./AllChanges";
import { PhotoSheet, type PhotoSide } from "./PhotoSheet";

/** What presses a button from the keyboard. */
const PRESS_KEYS = new Set(["Enter", " "]);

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
  /** Rejects when the answer was not saved; false: there was nothing to save, because the alert is gone. */
  onAnswer: (verdict: ShelfVerdict) => Promise<void | false>;
  /** "Saved. 153 left.", after an answer. */
  said: string;
  /** Walking through the alerts: back to the one before; null at the first. */
  onBack?: (() => void) | null;
  ahead: ReturnType<typeof photoAhead<ApiEventPhotos>>;
}

interface ChangePhotosProps extends Omit<ContentProps, "event" | "ahead" | "said"> {
  /** null: every alert of the queue has its answer. */
  event: ApiShelfEvent | null;
  /** Alerts still waiting, for "Saved. 153 left." */
  left?: number;
  /** "1 of 95" when the window walks through the alerts to confirm. */
  place: string | null;
  /** Alerts older than the queue's: a page of them is on its way, or could not be read. null: there is none. */
  older: "reading" | "failed" | null;
  onRetryOlder: () => void;
  onClose: () => void;
}

export function ChangePhotos({ event, place, left, older, onRetryOlder, onClose, onBack, onAnswer, ...content }: ChangePhotosProps) {
  const [ahead] = useState(() => photoAhead<ApiEventPhotos>());
  const { rows } = useShelfRows();
  const [saved, setSaved] = useState(false); // the last thing done here was an answer, and it is kept
  const said = saved ? savedText(left) : "";
  const back = onBack
    ? () => {
        setSaved(false);
        onBack();
      }
    : null;
  if (!event && older) {
    return (
      <Dialog name="change-photos" size={680} title="Alerts to confirm" said={said} onClose={onClose}>
        {older === "failed" ? <LoadFailed what="The alerts" onRetry={onRetryOlder} /> : <ChangesLoading rows={3} />}
      </Dialog>
    );
  }
  if (!event) {
    return (
      <Dialog
        name="change-photos"
        title="All alerts are confirmed."
        about="none left"
        note={said}
        said={said}
        onClose={onClose}
        footer={
          <div className="flex justify-between gap-2">
            <div>{back && <Button onClick={back}>Back</Button>}</div>
            <Button onClick={onClose}>Close</Button>
          </div>
        }
      >
        {null}
      </Dialog>
    );
  }
  const answer = async (verdict: ShelfVerdict) => {
    setSaved(false);
    setSaved((await onAnswer(verdict)) !== false);
  };
  return (
    <Dialog
      name="change-photos"
      about={changeId(event)}
      size={1040}
      bar
      title={event.sku_name}
      said={said}
      note={
        <>
          <span className="font-semibold text-[var(--text-primary)]">{changeTitle(event, rows?.find((r) => r.skuId === event.sku_id)?.seen)}</span> · {changeTime(event, content.now)}
          {place && ` · ${place}`}
          {gapTexts([event]).map((gap) => (
            <span key={gap} data-shelf-event-gap className="block text-note text-[var(--text-muted)]">
              {gap}
            </span>
          ))}
        </>
      }
      onClose={onClose}
    >
      {/* keyed: the next alert starts clean inside the same window */}
      <Content key={changeId(event)} event={event} ahead={ahead} said={said} onBack={back} onAnswer={answer} {...content} />
    </Dialog>
  );
}

function Content({ event, now, team, verdict, answered, loadPhotos, next, onPhotosFailed, onAnswer, said, onBack, ahead }: ContentProps) {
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
  const times = photoTimes(event, now);
  // the API sends no outlines both for a photo without the product and for a change older than the outlines
  const counted = (own: Box[], units?: number) => photos !== undefined && (own.length > 0 || units === 0);
  const sides: [PhotoSide, PhotoSide] = [
    { title: "Before", words: times.before, url: photos && photos.before_url, boxes: boxes.before, counted: counted(boxes.before, level?.before), gone: level?.before === 0 ? boxes.after : [] },
    { title: "After", words: times.after, url: photos && photos.after_url, boxes: boxes.after, counted: counted(boxes.after, level?.after), gone: level?.after === 0 ? boxes.before : [] },
  ];
  const opened = sides.find((s) => s.title === large);
  const asks = team && isAlert(event);
  const numbers = countedText(event, photos);

  const place = useRef<HTMLDivElement>(null);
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
    focusTitle(place.current?.closest("dialog"));
  };

  useAnswerKeys(
    (asked) => {
      if (large) return;
      if (asked === "compare") setComparing(both);
      else if (asks && seen) void answer(asked);
    },
    () => setComparing(false)
  );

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
    onBlur: () => setComparing(false),
    onKeyDown: (e: React.KeyboardEvent) => {
      if (!PRESS_KEYS.has(e.key)) return;
      e.preventDefault(); // else a key that is held presses the button again and again
      setComparing(true);
    },
    onKeyUp: (e: React.KeyboardEvent) => {
      if (!PRESS_KEYS.has(e.key)) return;
      e.preventDefault();
      setComparing(false);
    },
    // a screen reader cannot hold a button: its press lays the photo over and takes it away again
    onClick: (e: React.MouseEvent) => e.detail === 0 && setComparing((c) => !c),
    onContextMenu: (e: React.MouseEvent) => e.preventDefault(), // a finger that stays asks for a menu
  };

  return (
    <div ref={place} className={asks || onBack ? "" : "pb-5"}>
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
              empty={sides.every((s) => s.url === null)}
              onOpen={() => setLarge(side.title)}
              onRetry={links.reload}
              busy={links.busy}
            />
          ))}
        </div>
      )}
      {(numbers || both) && (
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          {numbers && (
            <p data-counted className="text-body text-[var(--text-secondary)]">
              {numbers}
            </p>
          )}
          {both && (
            <Button
              size={32}
              data-key={COMPARE_KEY}
              aria-keyshortcuts={COMPARE_KEY}
              aria-pressed={comparing}
              title="Hold it, or the key C: the photo after lies over the one before"
              className={`touch-none select-none max-sm:order-first ${PRESSED} ${KEY}`}
              {...hold}
            >
              Hold to compare
            </Button>
          )}
        </div>
      )}

      {(asks || onBack) && (
        <AnswerBar
          onBack={onBack}
          said={said}
          problem={asks && notSaved ? "Not saved. Try again." : null}
          note={asks && answered !== undefined && confirmText(answered)}
        >
          {asks && <Answers question="Is this alert right?" pressed={tried ?? verdict} busy={saving} disabled={!settled} keys onAnswer={(v) => void answer(v)} />}
        </AnswerBar>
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
