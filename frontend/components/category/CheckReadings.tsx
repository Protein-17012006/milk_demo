"use client";

// The window in which the team checks the doubtful readings, one photo and one question at a time. It answers as the alerts
// do: the keys R, W and U, Back to the one just answered, and how many are left.

import React, { useCallback, useState } from "react";
import { ApiError } from "@/lib/api";
import type { ApiProduct, ApiReviewQueueItem } from "@/lib/api-types";
import { count } from "@/lib/format";
import { afterAnswer, afterQueue, afterReplaced, savedText, startCheck, type Answer, type Reading } from "@/lib/reading-answer";
import { readingsToCheck } from "@/lib/team-work";
import { timeText } from "@/lib/time";
import { AnswerBar } from "@/components/common/AnswerBar";
import { BoxedPhoto, oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { FrameView } from "@/components/common/FrameView";
import { PhotoPaper } from "@/components/common/PhotoPaper";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Notice } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { ReadingQuestion } from "./WrongForm";

const SHAPE = "h-[min(46dvh,380px)]";

interface CheckReadingsProps {
  queue: ApiReviewQueueItem[];
  products: ApiProduct[];
  now: Date;
  /** Saves one answer; throws when the backend did not take it. */
  onSend: (reading: Reading, answer: Answer) => Promise<unknown>;
  onReread: () => Promise<ApiReviewQueueItem[] | null>;
  onClose: () => void;
}

export function CheckReadings({ queue, products, now, onSend, onReread, onClose }: CheckReadingsProps) {
  // the readings keep their places while the queue is read again, so "2 of 8" and Back mean something
  const [check, setCheck] = useState(() => startCheck(readingsToCheck(queue)));
  const [seen, setSeen] = useState(queue);
  const [sending, setSending] = useState<string | null>(null);
  const [saved, setSaved] = useState(false); // the last thing done here was an answer, and it is kept
  const [refused, setRefused] = useState<string | null>(null);
  const [large, setLarge] = useState(false);
  if (queue !== seen) {
    setSeen(queue);
    setCheck((held) => afterQueue(held, readingsToCheck(queue), sending));
  }

  const { list, current, done, answers } = check;
  const at = list.findIndex((item) => item.reading_id === current);
  const item = at === -1 ? null : list[at];
  const left = list.filter((i) => !answers.has(i.reading_id)).length;
  const place = item ? done.indexOf(item.reading_id) : -1;
  const before = place === -1 ? done[done.length - 1] : done[place - 1];

  const photo = usePhoto(item?.frame_presigned_url);
  // "Saved." is about the reading before, and must not stand under a form that is not saved yet
  const onEditing = useCallback((editing: boolean) => editing && setSaved(false), []);
  const said = saved ? savedText(left) : "";

  const save = async (reading: ApiReviewQueueItem, answer: Answer): Promise<boolean> => {
    try {
      await onSend(reading, answer);
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "READING_REPLACED") return false;
      const fresh = await onReread();
      if (!fresh) return false;
      setCheck((held) => afterReplaced(held, reading, readingsToCheck(fresh)));
      setRefused(error.message);
      return true;
    }
    setCheck((held) => afterAnswer(held, reading.reading_id, answer));
    setSaved(true);
    setRefused(null);
    void onReread();
    return true;
  };

  const send = async (reading: ApiReviewQueueItem, answer: Answer) => {
    setSending(reading.reading_id);
    setSaved(false);
    try {
      return await save(reading, answer);
    } finally {
      setSending(null);
    }
  };

  const back = before
    ? () => {
        setSaved(false);
        setRefused(null);
        setCheck((held) => ({ ...held, current: before }));
      }
    : null;

  if (!item)
    return (
      <>
        <Dialog
          name="check-readings"
          addressed
          about="none left"
          size={680}
          title="Readings to check"
          said={said}
          onClose={onClose}
          footer={
            <div className="flex justify-between gap-2">
              <div>{back && <Button onClick={back}>Back</Button>}</div>
              <Button onClick={onClose}>Close</Button>
            </div>
          }
        >
          <p className="py-4 text-body">{said && `${said} `}All readings are checked.</p>
        </Dialog>
      </>
    );

  const name = item.sku_id === "UNRECOGNIZED" ? "No product matched" : item.sku_name || item.sku_id;
  const taken = timeText(item.capture_timestamp, now);
  const layers = oneLayer(item.sku_id, item.bounding_box);
  return (
    <>
      <Dialog
        name="check-readings"
        addressed
        about={item.reading_id}
        size={680}
        bar
        title={`Readings to check · ${at + 1} of ${list.length}`}
        note={<span className="font-semibold text-[var(--text-primary)]">{name}</span>}
        said={said}
        onClose={onClose}
      >
        {refused && (
          <Notice tone="attention" className="mb-3">
            {refused}
          </Notice>
        )}
        {item.frame_presigned_url && photo === "failed" ? (
          <Notice tone="attention">The photo of {taken} can no longer be shown.</Notice>
        ) : (
          item.frame_presigned_url && (
            <PhotoPaper
              name="Reading"
              words={`Photo ${taken}`}
              units={item.bounding_box.length}
              shape={SHAPE}
              open={typeof photo === "object" ? { label: "Open the photo large", act: () => setLarge(true) } : undefined}
            >
              <BoxedPhoto
                url={item.frame_presigned_url}
                label={`${name}, ${count(item.bounding_box.length, "unit")} outlined`}
                layers={layers}
                focus={item.bounding_box}
                fill
                className="h-full w-full"
                loading={<Skeleton className="h-full w-full" />}
                failed={null}
              />
            </PhotoPaper>
          )
        )}
        <p data-counted className="mt-2.5 text-body text-[var(--text-secondary)]">
          Read as {count(item.unit_count, "unit")}, confidence {item.confidence_score.toFixed(2)}.
        </p>
        <AnswerBar onBack={back} said={said} note="Your answer takes it off this list. The number on the shelf does not change.">
          <ReadingQuestion
            key={item.reading_id}
            reading={item}
            products={products}
            chosen={answers.get(item.reading_id)}
            keys={typeof photo === "object" && !large}
            onSend={(answer) => send(item, answer)}
            onEditing={onEditing}
          />
        </AnswerBar>
      </Dialog>
      {large && item.frame_presigned_url && (
        <FrameView url={item.frame_presigned_url} title={name} takenAt={item.capture_timestamp} now={now} facesBlurred={0} layers={layers} onClose={() => setLarge(false)} />
      )}
    </>
  );
}
