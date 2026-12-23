"use client";

// The window of one change: the shelf before and after it, and under them, for the team, "was this alert right?".
// Opened from the number of alerts, it goes on to the next one after each answer.

import React, { useState } from "react";
import type { ApiEventPhotos, ApiShelfEvent, ShelfVerdict } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { changeText, changeTime, confirmText, gapText, isAlert } from "@/lib/changes";
import type { Box } from "@/lib/frame-geometry";
import { bucketIso } from "@/lib/time";
import { useJustShown } from "@/lib/use-just-shown";
import { useRead } from "@/lib/use-read";
import { BoxedPhoto, oneLayer } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { ChangesLoading } from "./AllChanges";

const ANSWERS: { id: ShelfVerdict; label: string }[] = [
  { id: "right", label: "Right" },
  { id: "wrong", label: "Wrong" },
  { id: "unsure", label: "Unsure" },
];

interface ContentProps {
  event: ApiShelfEvent;
  now: Date;
  team: boolean;
  /** The answer already given. */
  verdict: ShelfVerdict | undefined;
  /** Alerts of the last 14 days answered right or wrong, for the line under the buttons; undefined until read. */
  answered: number | undefined;
  loadPhotos: (storeId: string, eventKey: string) => Promise<ApiEventPhotos>;
  /** Rejects when the answer was not saved. */
  onAnswer: (verdict: ShelfVerdict) => Promise<void>;
}

interface ChangePhotosProps extends Omit<ContentProps, "event"> {
  /** null: every alert of the queue has its answer. */
  event: ApiShelfEvent | null;
  /** "1 of 95" when the window walks through the alerts to confirm. */
  place: string | null;
  /** Alerts older than the queue's: a page of them is on its way, or could not be read. null: there is none. */
  older: "reading" | "failed" | null;
  onRetryOlder: () => void;
  onClose: () => void;
}

export function ChangePhotos({ event, place, older, onRetryOlder, onClose, ...content }: ChangePhotosProps) {
  if (!event && older) {
    return (
      <Dialog name="change-photos" size={820} title="Alerts to confirm" onClose={onClose}>
        {older === "failed" ? <LoadFailed what="The alerts" onRetry={onRetryOlder} /> : <ChangesLoading rows={3} />}
      </Dialog>
    );
  }
  if (!event) {
    return (
      <Dialog
        name="change-photos"
        size={820}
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
  return (
    <Dialog
      name="change-photos"
      about={changeId(event)}
      size={820}
      title={event.sku_name}
      note={
        <>
          {changeText(event)} · {changeTime(event, content.now)}
          {place && ` · ${place}`}
          {gap && <span className="block text-note text-[var(--text-muted)]">{gap}</span>}
        </>
      }
      onClose={onClose}
    >
      {/* keyed: the next alert starts clean inside the same window */}
      <Content key={changeId(event)} event={event} {...content} />
    </Dialog>
  );
}

function Content({ event, now, team, verdict, answered, loadPhotos, onAnswer }: ContentProps) {
  const links = useRead(changeId(event), "", () => loadPhotos(event.store_id, event.event_key));
  const [large, setLarge] = useState<"Before" | "After" | null>(null);
  const [saving, setSaving] = useState<ShelfVerdict | null>(null);
  const [notSaved, setNotSaved] = useState(false);
  const [tried, setTried] = useState<ShelfVerdict | null>(null); // stays pressed when it could not be saved

  const photos = links.data;
  const justShown = useJustShown(photos !== undefined); // the buttons open with the photos
  // Both photos zoom to where the product is in either, so they show the same part of the shelf.
  const focus: Box[] = [...(photos?.before_boxes ?? []), ...(photos?.after_boxes ?? [])];
  const sides = [
    { title: "Before" as const, url: photos?.before_url, boxes: photos?.before_boxes ?? [] },
    { title: "After" as const, url: photos?.after_url, boxes: photos?.after_boxes ?? [] },
  ];
  const opened = sides.find((s) => s.title === large);

  const answer = async (v: ShelfVerdict) => {
    if (justShown()) return; // the second half of a double click on the alert before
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
  };

  return (
    <div className="space-y-4">
      {links.failed ? (
        <LoadFailed what="The photos" onRetry={links.reload} busy={links.busy} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {sides.map((side) => (
            <figure key={side.title} className="space-y-1.5">
              <figcaption className="text-note font-medium text-[var(--text-secondary)]">{side.title}</figcaption>
              {!photos ? (
                <Skeleton className="aspect-video w-full rounded-xl" />
              ) : side.url ? (
                <div className="relative overflow-hidden rounded-xl border border-[var(--border-subtle)]">
                  <BoxedPhoto
                    url={side.url}
                    label={`${side.title}: ${event.sku_name} on the shelf`}
                    layers={oneLayer(event.sku_name, side.boxes)}
                    focus={focus}
                    className="h-auto w-full"
                    loading={<Skeleton className="aspect-video w-full" />}
                    failed={
                      <div className="relative z-10">
                        <LoadFailed what="The photo" onRetry={links.reload} busy={links.busy} />
                      </div>
                    }
                  />
                  <button
                    type="button"
                    data-photo-open
                    aria-label={`${side.title}: open the photo large`}
                    onClick={() => setLarge(side.title)}
                    className={`absolute inset-0 cursor-zoom-in rounded-xl ${FOCUS_INSIDE}`}
                  />
                </div>
              ) : (
                <div className="flex aspect-video items-center justify-center rounded-xl border border-dashed border-[var(--border-strong)] px-3 text-center text-body text-[var(--text-muted)]">
                  Photo no longer kept
                </div>
              )}
            </figure>
          ))}
        </div>
      )}

      {team && isAlert(event) && (
        <div className="space-y-2">
          <div className="grid grid-cols-3 gap-2">
            {ANSWERS.map((a) => (
              <Button
                key={a.id}
                block
                aria-pressed={(tried ?? verdict) === a.id}
                busy={saving === a.id}
                disabled={!photos || saving !== null}
                onClick={() => void answer(a.id)}
                className="aria-pressed:border-[var(--text-primary)] aria-pressed:bg-[var(--surface-pill-hover)]"
              >
                {a.label}
              </Button>
            ))}
          </div>
          {notSaved && (
            <p role="alert" className="text-body text-[var(--danger-text)]">
              Not saved. Try again.
            </p>
          )}
          {answered !== undefined && <p className="text-note text-[var(--text-muted)]">{confirmText(answered)}</p>}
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
