"use client";

// The questions the page asks when something looks unusual, two at most, orange outline (3.2). Nothing when none.
// One strip: the two photos of the first question, both sentences, and the units of yesterday and today.

import React from "react";
import type { ApiCheckView, ApiModelPage, ApiQuestion } from "@/lib/api-types";
import { boxSpots, captionText, lineDays, lineTop, QUESTION_TAIL, questionText, shelfInSight } from "@/lib/model-questions";
import type { Spot } from "@/lib/model-picture";
import { useNow } from "@/lib/use-now";
import { MarkedPhoto } from "./MarkedPhoto";
import { NoData } from "./NoData";
import { UnitLine } from "./UnitLine";

export function Questions({ page }: { page: ApiModelPage }) {
  const [first, second] = page.questions;
  if (!first) return null;
  const views = [first.before, first.now];
  const spots = boxSpots(views);
  const days = lineDays(page.readings, page.now, page.display?.open_time ?? null, page.display?.close_time ?? null);
  const top = lineTop(days);
  const at = first.rule === "product_gone" ? undefined : first.at;
  const today = page.now.slice(0, 10);
  return (
    <section
      data-model-question={first.rule}
      aria-label="A question for you"
      className="flex flex-col items-start gap-x-5 gap-y-3 rounded-2xl border border-[var(--mark)] bg-[var(--canvas-bg)] px-4 py-3 xl:flex-row"
    >
      <div className="grid w-full grid-cols-2 gap-3 md:max-w-[476px] xl:w-[476px] xl:shrink-0">
        <Shot view={first.before} spots={spots} now={page.now} />
        <Shot view={first.now} spots={spots} now={page.now} />
      </div>
      <div className="flex w-full min-w-0 flex-1 flex-col gap-1.5 text-body text-[var(--text-secondary)]">
        <Sentence question={first} page={page} />
        {second && (
          <div data-model-question={second.rule}>
            <Sentence question={second} page={page} />
          </div>
        )}
        <p>{QUESTION_TAIL}</p>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 pt-1.5">
          <p className="col-span-2 text-note">Units per photo</p>
          {days.length === 0 && <NoData className="col-span-2">No readings to draw.</NoData>}
          {days.map((day) => (
            <div key={day.day} className="min-w-0">
              <p className="pb-1 text-note text-[var(--text-muted)]">{day.title}</p>
              {day.points.some((p) => p.value !== null) ? (
                <UnitLine
                  points={day.points}
                  name={`Units per photo, ${day.title}`}
                  each="reading"
                  top={top}
                  at={day.day === today ? at : undefined}
                  ends
                  height="h-28"
                />
              ) : (
                <NoData>No reading saw the shelf.</NoData>
              )}
              <p className="flex justify-between text-note text-[var(--text-muted)]">
                <span>{page.display?.open_time ?? "06:00"}</span>
                <span>{page.display?.close_time ?? "22:00"}</span>
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

/** The first sentence of the strip is its headline when it says that the shelf's count fell or is nothing. */
function Sentence({ question, page }: { question: ApiQuestion; page: ApiModelPage }) {
  const now = useNow();
  const { lead, rest } = questionText(question, page.sku_names, shelfInSight(page, now));
  return (
    <p className={question.rule === "product_gone" ? "" : "text-title font-medium text-[var(--text-primary)]"}>
      {lead && <strong className="font-medium text-[var(--text-primary)]">{lead}</strong>}
      {rest}
    </p>
  );
}

function Shot({ view, spots, now }: { view: ApiCheckView | null; spots: Spot[]; now: string }) {
  if (!view) return <NoData>No photo of that moment.</NoData>;
  const caption = captionText(view, now);
  return (
    <figure className="min-w-0">
      <MarkedPhoto url={view.url} alt={`Photo of the shelf, ${caption} framed`} boxes={view.boxes} around={spots} size={360} ratio={0.95} />
      <figcaption className="mt-0.5 text-note tabular-nums text-[var(--text-secondary)]">{caption}</figcaption>
    </figure>
  );
}
