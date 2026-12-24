"use client";

// The card "Are the alerts right?" of the Label page: what an alert is, how far the ten answers are, the two photos of the
// alert asked first (when the card stands on top), and the result once the answers are in. Answering happens in the window
// (useAlerts).

import React, { useEffect, useRef } from "react";
import { ALERTS_TITLE, GOAL, TOO_FEW, alertLine, countText, type AlertGoal } from "@/lib/alert-goal";
import type { ApiShelfEvent } from "@/lib/api";
import { levels } from "@/lib/changes";
import { BoxedPhoto, oneLayer, usePhoto } from "@/components/common/BoxedPhoto";
import { Button } from "@/components/ui/Button";
import { Card, focusHeading } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Alerts } from "./useAlerts";

const WHAT = "An alert says a product ran low or out. Answer ten, and this page says how often alerts are right.";
// balanced: the last line never holds a word or two alone. A card with nothing beside its words gives them a wider line.
const WORDS = "text-balance text-body text-[var(--text-secondary)]";
const WIDE = "max-w-[80ch]";
const BESIDE = "max-w-[60ch]";
/** Both photos, or their places while they are on the way. */
const PAIR = "grid grid-cols-2 gap-3";
const FRAME = "aspect-[4/3] overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)]";

/** onTop: no frames wait, so this is the page's work: the photos and the orange button. */
export function AlertsCard({ alerts, onTop, now }: { alerts: Alerts; onTop: boolean; now: Date }) {
  const { goal, first, photos, more, check } = alerts;
  const before = usePhoto(photos.data?.before_url, photos.at);
  const after = usePhoto(photos.data?.after_url, photos.at);

  // Closing the window after the last answer finds another card: the button that opened it is gone, or is now Review more,
  // where a second Enter would ask again. The heading takes the focus then; else it goes back to the button by itself.
  const openedAs = useRef<{ state: AlertGoal["state"] | undefined } | null>(null);
  useEffect(() => {
    if (alerts.open) {
      openedAs.current ??= { state: goal?.state };
      return;
    }
    const was = openedAs.current;
    openedAs.current = null;
    if (!was || !goal || (goal.state === was.state && (goal.state === "ask" || document.activeElement !== document.body))) return;
    const heading = document.querySelector<HTMLElement>("[data-alerts-card] h2");
    if (heading) focusHeading(heading);
  }, [alerts.open, goal]);

  if (!goal && alerts.failed) {
    return (
      <Card data-alerts-card="failed" title={ALERTS_TITLE}>
        <LoadFailed what="The alerts" onRetry={alerts.retry} busy={alerts.busy} />
      </Card>
    );
  }
  if (goal?.state === "few") {
    return <Card data-alerts-card="few" title={ALERTS_TITLE} note={<p className="text-balance">{TOO_FEW}</p>} />;
  }
  if (goal?.state === "done") {
    // on the narrowest screens the button does not fit beside the heading: it stands under the result, as wide as the card
    return (
      <Card
        data-alerts-card="done"
        title={ALERTS_TITLE}
        action={
          more && (
            <Button onClick={check} className="max-[359px]:hidden">
              Review more
            </Button>
          )
        }
      >
        <p className="flex flex-wrap items-baseline gap-x-2.5">
          <span className="text-number font-semibold tabular-nums tracking-[-0.02em] text-[var(--text-primary)]">
            {goal.right} of {goal.answered}
          </span>
          <span className="text-balance text-body text-[var(--text-secondary)]">alerts were right, from the camera&apos;s last 14 days.</span>
        </p>
        {more && (
          <Button block onClick={check} className="mt-3 min-[360px]:hidden">
            Review more
          </Button>
        )}
      </Card>
    );
  }

  const button = goal ? (
    <Button kind={onTop ? "main" : "neutral"} data-alerts-waiting onClick={check} className={onTop ? "max-md:w-full" : ""}>
      Review alerts
    </Button>
  ) : (
    <Skeleton className="h-9 w-28 rounded-full max-md:h-10" />
  );
  // what the alerts hold is not known yet (below the frames, or asked for again): no place for photos until it is
  if (!onTop || !goal) {
    return (
      <Card data-alerts-card="ask" title={ALERTS_TITLE} action={button}>
        <p className={`${WORDS} ${WIDE}`}>{WHAT}</p>
        <Progress goal={goal} className="mt-2" />
      </Card>
    );
  }

  // a photo that is gone or does not load takes the place of both away: the card says it all without them
  const url = photos.data;
  const pictured = first !== null && !photos.failed && (!url || (Boolean(url.before_url && url.after_url) && before !== "failed" && after !== "failed"));
  return (
    <Card data-alerts-card="ask">
      <div className={pictured ? "grid gap-x-6 gap-y-4 xl:grid-cols-[minmax(0,1fr)_320px] xl:items-center" : ""}>
        {pictured && <Pictures event={first} alerts={alerts} now={now} />}
        <div className="min-w-0">
          <h2 className="text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{ALERTS_TITLE}</h2>
          <p className={`mt-1 ${WORDS} ${pictured ? BESIDE : WIDE}`}>{WHAT}</p>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-x-5 gap-y-3 xl:justify-start">
            <Progress goal={goal} />
            {button}
          </div>
        </div>
      </div>
    </Card>
  );
}

/** Ten places, filled one by one. */
function Progress({ goal, className = "" }: { goal: AlertGoal | null; className?: string }) {
  if (!goal) return <Skeleton className={`h-[19px] w-40 ${className}`} />; // as high as the line it stands for
  return (
    <p data-answers className={`flex flex-wrap items-center gap-x-2.5 gap-y-1 ${className}`}>
      <span aria-hidden="true" className="flex gap-1">
        {Array.from({ length: GOAL }, (_, i) => (
          <span key={i} className={`h-2 w-2 rounded-full ${i < goal.answered ? "bg-[var(--text-secondary)]" : "border border-[var(--line)]"}`} />
        ))}
      </span>
      <span className="text-body tabular-nums text-[var(--text-secondary)]">{countText(goal, false)}</span>
    </p>
  );
}

/** The shelf before and after, both cut to where the product is in either, as in the window. */
function Pictures({ event, alerts, now }: { event: ApiShelfEvent; alerts: Alerts; now: Date }) {
  const { photos, check } = alerts;
  const boxes = { Before: photos.data?.before_boxes ?? [], After: photos.data?.after_boxes ?? [] };
  const focus = [...boxes.Before, ...boxes.After];
  const level = levels(event);
  const sides = [
    { title: "Before" as const, url: photos.data?.before_url, gone: level?.before === 0 ? boxes.After : [] },
    { title: "After" as const, url: photos.data?.after_url, gone: level?.after === 0 ? boxes.Before : [] },
  ];
  return (
    // the button beside them does the same, for the keyboard
    <div data-alert-photos onClick={check} className="min-w-0 cursor-pointer">
      <div className={PAIR}>
        {sides.map((side) => (
          <figure key={side.title} className="min-w-0">
            <div className={FRAME}>
              {side.url ? (
                <BoxedPhoto
                  url={side.url}
                  linkAt={photos.at}
                  label={`${side.title}: ${event.sku_name} on the shelf, ${boxes[side.title].length} outlined`}
                  layers={oneLayer(event.sku_name, boxes[side.title])}
                  focus={focus}
                  fill
                  gone={side.gone}
                  className="h-full w-full"
                  loading={<Skeleton className="h-full w-full" />}
                  failed={null}
                />
              ) : (
                <Skeleton className="h-full w-full" />
              )}
            </div>
            <figcaption className="pt-1.5 text-body font-medium text-[var(--text-primary)]">{side.title}</figcaption>
          </figure>
        ))}
      </div>
      <p data-alert-line className="text-note text-[var(--text-secondary)]">
        {alertLine(event, now)}
      </p>
    </div>
  );
}
