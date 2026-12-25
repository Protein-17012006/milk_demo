"use client";

// The first card of the Model page: of 100 units, how many are right, missed and called something else (3.3).

import React, { useRef } from "react";
import { Button, FOCUS } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage, ApiModelScore, ApiVersionBefore } from "@/lib/api-types";
import { noScoreText, sampleOf, topLine, type PhotoFilter } from "@/lib/model-page";
import { hiddenText, labelText, likelyText, newerText, quietText, scoreNote, versionBefore } from "@/lib/model-score";
import { useNow } from "@/lib/use-now";
import { GroupFunnel } from "./GroupFunnel";
import { LostGroups } from "./LostGroups";
import { NoData } from "./NoData";
import { useOpenPhotos } from "./photos-context";
import { ShareBar } from "./ShareBar";

const NOT_SPLIT = "Not split by place: no shelf line was drawn for these days.";
// under a live score's place, "these days" would be read as the new version's
const BEFORE_NOT_SPLIT = "Not split by place for the version before: no shelf line was drawn for its days.";

type Open = (filter: PhotoFilter) => void;

const NUMBER = "flex items-baseline gap-1.5 rounded-md text-left max-md:flex-col max-md:items-start max-md:gap-0.5";

/** The three whole numbers; missed and called something else open their photos. */
function Numbers({ of100: [right, missed, wrong], old, open }: { of100: [number, number, number]; old: boolean; open: Open }) {
  const big = `text-number font-semibold tabular-nums ${old ? "text-[var(--text-muted)]" : "text-[var(--text-primary)]"}`;
  const word = "text-body text-[var(--text-secondary)]";
  const picked = (kind: "missed" | "wrong_name", hook: "missed" | "wrong", n: number, words: string) => (
    <button type="button" data-model-number={hook} onClick={() => open({ kind })} className={`${NUMBER} group min-h-8 cursor-pointer max-md:min-h-11 ${FOCUS}`}>
      <span className={`${big} underline decoration-[var(--mark)] decoration-[3px] underline-offset-[5px]`}>{n}</span>{" "}
      <span className={`${word} underline-offset-4 group-hover:underline`}>{words} ›</span>
    </button>
  );
  return (
    <div className="flex flex-wrap items-baseline gap-x-7 gap-y-1 max-md:grid max-md:grid-cols-[1fr_1fr_2.2fr] max-md:gap-2">
      <span data-model-number="right" className={NUMBER}>
        <span className={big}>{right}</span> <span className={word}>right</span>
      </span>
      {picked("missed", "missed", missed, "missed")}
      {picked("wrong_name", "wrong", wrong, "called something else")}
    </div>
  );
}

/** While the live version has no score: the one of the version before, in grey. */
function Before({ before, liveSince, open }: { before: ApiVersionBefore | null; liveSince: string | null; open: Open }) {
  const view = versionBefore(before, liveSince);
  if (!view || !before) return null;
  const see = (kind: "missed" | "wrong_name", words: string) => (
    <Button kind="words" size={32} onClick={() => open({ kind, version: before.version })}>
      {words} ›
    </Button>
  );
  return (
    <div data-model-before className="space-y-2">
      <p className="text-note text-[var(--text-muted)]">
        The version before: {view.right} right, {see("missed", `${view.missed} missed`)}, {see("wrong_name", `${view.wrong} called something else`)}, {view.dates}.
      </p>
      <ShareBar right={view.right} missed={view.missed} wrong={view.wrong} label={`The version before, ${view.dates}, of 100 units`} grey />
    </div>
  );
}

function Scored({ page, score, of100, open }: { page: ApiModelPage; score: ApiModelScore; of100: [number, number, number]; open: Open }) {
  const [right, missed, wrong] = of100;
  const note = scoreNote(score);
  const old = score.state === "old";
  const small = "text-note text-[var(--text-muted)]";
  return (
    <>
      {note && <p className={`text-note ${score.state === "early" ? "text-[var(--cta-soft-text)]" : "text-[var(--text-secondary)]"}`}>{note}</p>}
      <Numbers of100={of100} old={old} open={open} />
      <ShareBar
        right={right}
        missed={missed}
        wrong={wrong}
        label="Of 100 units"
        grey={old}
        pale={score.state === "early" || sampleOf({ of: score.of, days: score.days }) !== "full"}
      />
      {/* above the funnel's lines, and left of the lost part they start from */}
      <div className="relative z-10 space-y-0.5 lg:pr-[var(--lost)]" style={{ "--lost": `${missed + wrong + 1}%` } as React.CSSProperties}>
        <p className={small}>{likelyText(score, page.days, page.live_version)}</p>
        <p className={small}>{labelText(score)}</p>
        {newerText(score) && <p className={small}>{newerText(score)}</p>}
      </div>
    </>
  );
}

/** unread: the page could not be read again. */
export function ScoreCard({ page, unread }: { page: ApiModelPage; unread?: boolean }) {
  const open = useOpenPhotos();
  const card = useRef<HTMLDivElement>(null);
  const now = useNow();
  const score = page.score;
  const of100 = score && score.state !== "none" ? score.of_100 : null;
  const quiet = quietText(page, topLine(page, now, unread).counting);
  const before = score && !of100 ? versionBefore(page.version_before, page.live_since) : null;
  const hidden = score && of100 ? hiddenText(score, page.groups) : null;
  return (
    <Card data-model-score data-state={score?.state ?? "none"}>
      <div ref={card} className={`relative space-y-2 ${score?.state === "old" ? "grayscale" : ""}`}>
        <GroupFunnel within={card} />
        {quiet && <p className="border-b border-[var(--border-subtle)] pb-2 text-body text-[var(--text-secondary)]">{quiet}</p>}
        <h2 className={`text-title font-medium tracking-[-0.01em] ${score?.state === "old" ? "text-[var(--text-muted)]" : "text-[var(--text-primary)]"}`}>
          Of 100 units you can see on the shelf
        </h2>
        {score && of100 ? (
          <Scored page={page} score={score} of100={of100} open={open} />
        ) : (
          <>
            <NoData>{score ? noScoreText(score) : "No score yet: no version is live."}</NoData>
            {score && <Before before={page.version_before} liveSince={page.live_since} open={open} />}
          </>
        )}
        {of100 && page.groups && <LostGroups page={page} />}
        {of100 && !page.groups && <p className="text-note text-[var(--text-muted)]">{NOT_SPLIT}</p>}
        {score && !of100 && (before?.notSplit ? <p className="text-note text-[var(--text-muted)]">{BEFORE_NOT_SPLIT}</p> : !before && <NoData>Not enough labelled photos to say where units are lost.</NoData>)}
        {hidden && <p className="text-note text-[var(--text-muted)]">{hidden}</p>}
      </div>
    </Card>
  );
}
