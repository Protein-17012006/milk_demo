"use client";

// The window of one change: the shelf before and after it on two sheets of paper and the number the page counted. Where the
// team reviews alerts (Label) it also asks about it (`ask`); everywhere else it is only for looking.

import React, { useEffect, useRef, useState } from "react";
import type { ApiEventPhotos, ApiShelfEvent, ShelfVerdict } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeTitle, gapTexts } from "@/lib/change-words";
import type { SeenAgain } from "@/lib/check-shelf";
import { changeTime, isAlert, levels } from "@/lib/changes";
import type { Box } from "@/lib/frame-geometry";
import { photoAhead } from "@/lib/photo-ahead";
import { countedText, photoTimes } from "@/lib/photo-days";
import { COMPARE_KEY, openAnswers } from "@/lib/photo-keys";
import { readPhoto } from "@/lib/photo-store";
import { bucketIso } from "@/lib/time";
import { useJustShown } from "@/lib/use-just-shown";
import { useRead } from "@/lib/use-read";
import { AnswerBar, Answers, KEY, PRESSED, useAnswerKeys } from "@/components/common/AnswerBar";
import { oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { Button } from "@/components/ui/Button";
import { Dialog, focusTitle } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { PhotoSheet, type PhotoSide } from "./PhotoSheet";

/** The window while the team is asked: one height through the whole walk, so the answer buttons at its foot do not move
 * under somebody who presses them ten times. Room for the two photos (never wider than the max-w under them) and 280px
 * around them; a phone's window fills the screen. What does not fit scrolls above the buttons. */
const ASKING = "h-[min(92dvh,calc(min(1000px,100vw-72px,max(520px,(100dvh-340px)*8/3))*3/8+280px))] max-sm:h-[calc(100dvh-16px)]";

/** What presses a button from the keyboard. */
const PRESS_KEYS = new Set(["Enter", " "]);

/** The team is asked about the change on show. */
export interface Ask {
  /** How far the answers are: "3 of 10 answers". */
  place: string;
  /** The answer already given. */
  verdict: ShelfVerdict | undefined;
  /** "Saved. 7 left.", after an answer. */
  said: string;
  /** What is asked about this one: "In the After photo, are only 1 or 2 left?". */
  question: string;
  /** The alert after this one: its photos are read while this one is looked at. loadPhotos must then do nothing but
   * read, because it is called for an alert that is not open; what a failure means goes into onPhotosFailed. */
  next: ApiShelfEvent | null;
  /** Back to the one before; null at the first. */
  onBack: (() => void) | null;
  /** Rejects when the answer was not saved; false: there was nothing to save, because the alert is gone. */
  onAnswer: (verdict: ShelfVerdict) => Promise<void | false>;
  /** The photos of the alert on show could not be read. */
  onPhotosFailed: (error: unknown, event: ApiShelfEvent) => void;
}

/** What stands in the window when it has no change to show: the result of the answers, no alert, alerts on their way. */
export interface Over {
  title: string;
  /** Another one: the title takes the focus and is read aloud. */
  about: string;
  size?: 480 | 680;
  note?: React.ReactNode;
  said?: string;
  footer?: React.ReactNode;
  children?: React.ReactNode;
}

interface ContentProps {
  event: ApiShelfEvent;
  now: Date;
  loadPhotos: (storeId: string, eventKey: string) => Promise<ApiEventPhotos>;
  /** Without it the window is only for looking. */
  ask?: Ask;
  ahead: ReturnType<typeof photoAhead<ApiEventPhotos>>;
}

interface ChangePhotosProps extends Omit<ContentProps, "event" | "ahead"> {
  /** null only with `over`. */
  event: ApiShelfEvent | null;
  /** The product was counted again after this change said it ran out: for the pages that already know; the window reads
   * nothing to find out. */
  seen?: SeenAgain | null;
  over?: Over | null;
  onClose: () => void;
}

export function ChangePhotos({ event, seen, over, now, loadPhotos, ask, onClose }: ChangePhotosProps) {
  const [ahead] = useState(() => photoAhead<ApiEventPhotos>());
  // One Dialog element for both, so the window stays the same window (and one step of the browser's Back).
  if (over || !event) {
    return (
      <Dialog
        name="change-photos"
        size={over?.size}
        title={over?.title}
        about={over?.about}
        note={over?.note}
        said={over?.said}
        footer={over?.footer}
        onClose={onClose}
      >
        {over?.children ?? null}
      </Dialog>
    );
  }
  return (
    <Dialog
      name="change-photos"
      about={changeId(event)}
      size={1040}
      bar
      height={ask ? ASKING : undefined}
      title={event.sku_name}
      said={ask?.said}
      note={
        <>
          <span className="font-semibold text-[var(--text-primary)]">{changeTitle(event, seen)}</span> · {changeTime(event, now)}
          {ask && ` · ${ask.place}`}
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
      <Content key={changeId(event)} event={event} now={now} loadPhotos={loadPhotos} ask={ask} ahead={ahead} />
    </Dialog>
  );
}

function Content({ event, now, loadPhotos, ask, ahead }: ContentProps) {
  const links = useRead(changeId(event), "", () =>
    ahead.take(changeId(event), () => loadPhotos(event.store_id, event.event_key)).catch((error: unknown) => {
      ask?.onPhotosFailed(error, event);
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
  const answers = openAnswers(settled, links.failed);
  const justShown = useJustShown(answers.length > 0); // the answers open with the photos, or when they cannot be read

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
  const asks = ask !== undefined && isAlert(event);
  const numbers = countedText(event, photos);

  const place = useRef<HTMLDivElement>(null);
  const sending = useRef(false);
  const answer = async (v: ShelfVerdict) => {
    if (!ask || sending.current || justShown()) return; // justShown: the second half of a double click on the alert before
    sending.current = true;
    setSaving(v);
    setTried(v);
    setNotSaved(false);
    try {
      await ask.onAnswer(v);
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
  const [nextStore, nextKey] = [ask?.next?.store_id, ask?.next?.event_key];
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
    <div ref={place} className={ask ? "flex min-h-full flex-col" : "pb-5"}>
      <div className={ask ? "pb-3" : ""}>
        {links.failed ? (
          <LoadFailed what="The photos" onRetry={links.reload} busy={links.busy} />
        ) : (
          // asked about it, on a low screen the photos give way (340px: all that stands around them), so that the time, the counts
          // and the sentence under them are read before answering; never narrower than 520px
          <div className={`grid gap-x-4 gap-y-2.5 sm:grid-cols-2 ${ask ? "sm:mx-auto sm:max-w-[max(520px,calc((100dvh-340px)*8/3))]" : ""}`}>
            {sides.map((side, i) => (
              <PhotoSheet
                key={side.title}
                side={side}
                linkAt={links.at}
                product={event.sku_name}
                focus={focus}
                over={comparing && i === 0 ? sides[1] : null}
                oneShape={ask !== undefined}
                empty={sides.every((s) => s.url === null)}
                // justShown: the second half of the double click that opened the window must not land on a photo
                onOpen={() => !justShown() && setLarge(side.title)}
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
      </div>

      {ask && (
        <AnswerBar onBack={ask.onBack} said={ask.said} problem={asks && notSaved ? "Not saved. Try again." : null}>
          {asks && <Answers question={ask.question} pressed={tried ?? ask.verdict} busy={saving} open={answers} onAnswer={(v) => void answer(v)} />}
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
