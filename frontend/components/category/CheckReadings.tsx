"use client";

// The window in which the team checks the doubtful readings, one photo and one question at a time.

import React, { useState } from "react";
import { ApiError } from "@/lib/api";
import type { ApiProduct, ApiReviewQueueItem } from "@/lib/api-types";
import { count } from "@/lib/format";
import { mergeReadings, nextUnanswered, replaceReading, savedText, type Answer, type Reading } from "@/lib/reading-answer";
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
  const [list, setList] = useState(() => readingsToCheck(queue));
  const [current, setCurrent] = useState<string | null>(() => list[0]?.reading_id ?? null);
  const [answers, setAnswers] = useState<ReadonlyMap<string, Answer>>(() => new Map());
  const [done, setDone] = useState<string[]>([]); // answered, in the order first answered
  const [notice, setNotice] = useState<{ saved: true } | { saved: false; text: string } | null>(null);

  const at = list.findIndex((item) => item.reading_id === current);
  const item = at === -1 ? null : list[at];
  const left = list.filter((i) => !answers.has(i.reading_id)).length;
  const place = item ? done.indexOf(item.reading_id) : -1;
  const before = place === -1 ? done[done.length - 1] : done[place - 1];

  const send = async (reading: ApiReviewQueueItem, answer: Answer): Promise<boolean> => {
    try {
      await onSend(reading, answer);
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "READING_REPLACED") return false;
      const fresh = await onReread();
      if (!fresh) return false;
      const waiting = readingsToCheck(fresh);
      const newer = waiting.find((i) => i.queue_key === reading.queue_key && i.reading_id !== reading.reading_id);
      const next = replaceReading(mergeReadings(list, waiting), at, newer?.reading_id ?? null);
      setList(next);
      setCurrent(newer?.reading_id ?? next[nextUnanswered(next, new Set(answers.keys()), at - 1)]?.reading_id ?? null);
      setNotice({ saved: false, text: error.message });
      return true;
    }
    const answered = new Map(answers).set(reading.reading_id, answer);
    setAnswers(answered);
    setDone((d) => (d.includes(reading.reading_id) ? d : [...d, reading.reading_id]));
    setNotice({ saved: true });
    setCurrent(list[nextUnanswered(list, new Set(answered.keys()), at)]?.reading_id ?? null);
    void onReread().then((fresh) => {
      if (fresh) setList((held) => mergeReadings(held, readingsToCheck(fresh)));
    });
    return true;
  };

  const back = before && (
    <Button
      kind="quiet"
      onClick={() => {
        setNotice(null);
        setCurrent(before);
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
