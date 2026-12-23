"use client";

// The window in which the team checks the doubtful readings, one photo and one question at a time.

import React, { useState } from "react";
import { ApiError } from "@/lib/api";
import type { ApiProduct, ApiReviewQueueItem } from "@/lib/api-types";
import { count } from "@/lib/format";
import { afterAnswer, afterQueue, afterReplaced, savedText, startCheck, type Answer, type Reading } from "@/lib/reading-answer";
import { readingsToCheck } from "@/lib/team-work";
import { timeText } from "@/lib/time";
import { BoxedPhoto, oneLayer } from "@/components/common/BoxedPhoto";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Notice } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { ReadingQuestion } from "./WrongForm";

const PHOTO = "h-[min(46dvh,340px)] w-full rounded-xl bg-[var(--surface-subtle)]";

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
  const [notice, setNotice] = useState<{ saved: true } | { saved: false; text: string } | null>(null);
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

  const save = async (reading: ApiReviewQueueItem, answer: Answer): Promise<boolean> => {
    try {
      await onSend(reading, answer);
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "READING_REPLACED") return false;
      const fresh = await onReread();
      if (!fresh) return false;
      setCheck((held) => afterReplaced(held, reading, readingsToCheck(fresh)));
      setNotice({ saved: false, text: error.message });
      return true;
    }
    setCheck((held) => afterAnswer(held, reading.reading_id, answer));
    setNotice({ saved: true });
    void onReread();
    return true;
  };

  const send = async (reading: ApiReviewQueueItem, answer: Answer) => {
    setSending(reading.reading_id);
    try {
      return await save(reading, answer);
    } finally {
      setSending(null);
    }
  };

  const back = before && (
    <Button
      kind="quiet"
      onClick={() => {
        setNotice(null);
        setCheck((held) => ({ ...held, current: before }));
      }}
    >
      Back
    </Button>
  );
  const name = item && (item.sku_id === "UNRECOGNIZED" ? "No product matched" : item.sku_name || item.sku_id);
  const taken = item && timeText(item.capture_timestamp, now);

  return (
    <Dialog
      name="check-readings"
      about={item?.reading_id ?? "none left"}
      size={680}
      title={item ? `Readings to check · ${at + 1} of ${list.length}` : "Readings to check"}
      onClose={onClose}
      footer={
        item ? (
          back && <div className="flex">{back}</div>
        ) : (
          <div className="flex justify-between gap-2">
            <div>{back}</div>
            <Button onClick={onClose}>Close</Button>
          </div>
        )
      }
    >
      {!item ? (
        <p className="py-4 text-body">All readings are checked.</p>
      ) : (
        <div className="space-y-3">
          {notice && (
            <Notice tone={notice.saved ? "info" : "attention"}>{notice.saved ? savedText(left) : notice.text}</Notice>
          )}
          <div>
            <p className="text-body font-medium">{name}</p>
            <p className="text-note text-[var(--text-muted)]">
              {count(item.unit_count, "unit")} read at {taken} · confidence {item.confidence_score.toFixed(2)}
            </p>
          </div>
          {item.frame_presigned_url && (
            <BoxedPhoto
              url={item.frame_presigned_url}
              label={`${name}, ${count(item.bounding_box.length, "unit")} outlined`}
              layers={oneLayer(item.sku_id, item.bounding_box)}
              focus={item.bounding_box}
              close
              numbered
              className={PHOTO}
              loading={<Skeleton className={PHOTO} />}
              failed={<Notice tone="attention">The photo of {taken} can no longer be shown.</Notice>}
            />
          )}
          <ReadingQuestion
            key={item.reading_id}
            reading={item}
            products={products}
            chosen={answers.get(item.reading_id)}
            onSend={(answer) => send(item, answer)}
          />
          <p className="text-note text-[var(--text-muted)]">Your answer takes it off this list. The number on the shelf does not change.</p>
        </div>
      )}
    </Dialog>
  );
}
