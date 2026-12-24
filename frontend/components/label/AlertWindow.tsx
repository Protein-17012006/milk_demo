"use client";

// The window where the alerts are answered one after the other: the one a change's photos open in (ChangePhotos), with the
// three answers under it, and the result once the ten are in. The walk through the alerts is held by useAlerts.

import React, { useEffect, useRef } from "react";
import { alertQuestion, countText, endWords, type AlertGoal } from "@/lib/alert-goal";
import type { ApiEventPhotos, ApiShelfEvent, ShelfVerdict } from "@/lib/api";
import { savedText } from "@/lib/reading-answer";
import { useJustShown } from "@/lib/use-just-shown";
import { ChangesLoading } from "@/components/reports/AllChanges";
import { ChangePhotos, type Ask, type Over } from "@/components/reports/ChangePhotos";
import { Button } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";

export interface Walk {
  queue: ApiShelfEvent[];
  index: number;
  /** More was asked for after the ten: there is no number to count towards. */
  free: boolean;
  /** Back was pressed: the alert is shown, not the result. */
  back: boolean;
  /** An answer was saved just now. */
  saved: boolean;
  /** A line of Home opened it: closed, it goes back there. */
  fromHome: boolean;
}

interface Shown {
  walk: Walk;
  /** null until the alerts were read. */
  goal: AlertGoal | null;
  /** The answer the alert at walk.index has. */
  verdict?: ShelfVerdict;
  /** How many alerts were read, answered or not. */
  total: number;
  /** Older alerts are still to be read. */
  older: boolean;
  /** There is something left to ask about after the ten. */
  more: boolean;
  /** What the window waits for did not come. */
  broken: boolean;
  busy: boolean;
  retry: () => void;
  now: Date;
  loadPhotos: (storeId: string, eventKey: string) => Promise<ApiEventPhotos>;
  onAnswer: Ask["onAnswer"];
  onPhotosFailed: Ask["onPhotosFailed"];
  onBack: () => void;
  onMore: () => void;
  onClose: () => void;
}

export function AlertWindow({ walk, goal, verdict, total, older, more, broken, busy, retry, now, loadPhotos, onAnswer, onPhotosFailed, onBack, onMore, onClose }: Shown) {
  const current = walk.queue[walk.index] ?? null;
  const result = goal?.state === "done" && !walk.free && !walk.back;
  // opened from its address with too few alerts to ever reach the answers, it says what the card says
  const atStart = walk.index === 0 && !walk.back && !walk.free;
  const none = (!current && !older) || (atStart && goal?.state === "few");
  const end = goal && (result || none) ? (result ? "result" : "end") : null;
  // at the end nothing more is counted: "10 left" would contradict "No more alerts to review."
  const said = walk.saved ? savedText(end || walk.free || !goal?.left ? undefined : goal.left) : "";

  // the answers are gone with their buttons: Close takes the keyboard, and a press in that moment was meant for them
  const closeButton = useRef<HTMLButtonElement>(null);
  const justEnded = useJustShown(end);
  useEffect(() => {
    if (end) closeButton.current?.focus({ preventScroll: true });
  }, [end]);

  // what stands in the window: an alert, or (over) the result, the end of the list, or what it waits for
  let ask: Ask | undefined;
  let over: Over | null = null;
  if (goal && end) {
    const words = endWords(goal, total, atStart);
    over = {
      title: words.title,
      note: words.note,
      about: end,
      said,
      footer: (
        <div className="flex flex-wrap items-center justify-end gap-2">
          {walk.index > 0 && (
            <Button onClick={onBack} className="mr-auto">
              Back
            </Button>
          )}
          {end === "result" && more && <Button onClick={() => !justEnded() && onMore()}>Review more</Button>}
          <Button ref={closeButton} onClick={() => !justEnded() && onClose()}>
            Close
          </Button>
        </div>
      ),
    };
  } else if (goal && current) {
    ask = {
      place: countText(goal, walk.free),
      verdict,
      said,
      question: alertQuestion(current.type),
      next: walk.queue[walk.index + 1] ?? null,
      onBack: walk.index > 0 ? onBack : null,
      onAnswer,
      onPhotosFailed,
    };
  } else {
    over = {
      title: "Alerts to review",
      about: "loading",
      size: 680,
      said,
      children: broken ? <LoadFailed what="The alerts" onRetry={retry} busy={busy} /> : <ChangesLoading rows={3} />,
    };
  }

  return <ChangePhotos event={ask ? current : null} over={over} now={now} loadPhotos={loadPhotos} ask={ask} onClose={onClose} />;
}
