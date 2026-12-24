"use client";

// The card of the frames that wait: how many, what labelling them is for, what one takes, and Start, beside the photo of the
// frame that opens first; under them the other days. The photo is cut to the shelf and drawn bare: some frames are hidden
// test frames, so it carries no box, no name and no frame id.

import React from "react";
import Link from "next/link";
import type { ApiLabelHome, ApiLabelJob } from "@/lib/api";
import type { Box } from "@/lib/frame-geometry";
import { eachText, firstText, framesTitle, halfText, jobTitle, kindSentence, mineText, towardsText, trainingOn } from "@/lib/label-home";
import { BoxedPhoto, usePhoto } from "@/components/common/BoxedPhoto";
import { Button, FOCUS } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { JobChips, JobList } from "./JobList";
import { Kbd } from "./ProductPicker";

// balanced: the last line never holds a word or two alone. A card with nothing beside its words gives them a wider line.
const WORDS = "text-balance text-body text-[var(--text-secondary)]";
const WIDE = "max-w-[80ch]";
const BESIDE = "max-w-[60ch]";

/** The next frame's photo: undefined while it is on its way, null where none is shown. shelf: where the units stand in it,
 * for cutting it only. */
export type NextPhoto = { url: string; shelf: Box[]; at: number | undefined } | null | undefined;

interface FramesCardProps {
  /** null: the list was not read. */
  home: ApiLabelHome | null;
  failed: boolean;
  busy: boolean;
  /** The list is old (read again, or the read failed) or the studio is open: it is grey and starts nothing. */
  old: boolean;
  onRetry: () => void;
  photo: NextPhoto;
  /** `chain`: the other jobs follow by themselves. */
  onStart: (job: ApiLabelJob, chain: boolean) => void;
}

export function FramesCard({ home, failed, busy, old, onRetry, photo, onStart }: FramesCardProps) {
  const image = usePhoto(photo?.url, photo?.at);
  const problem = failed && <LoadFailed what="The list of frames" busy={busy} onRetry={onRetry} />;
  // the page shows this card without a list only to say that the list did not come
  if (!home) {
    return (
      <Card data-frames-card title={framesTitle(0)}>
        {problem}
      </Card>
    );
  }

  const { jobs, did } = home;
  const job = jobs[0];
  const grey = old ? "opacity-50" : "";
  if (!job) {
    const mine = mineText(did);
    return (
      <div className="space-y-2">
        {problem}
        <Card
          data-frames-card
          title={framesTitle(0)}
          // both sentences in the note, as close together as the lines of the card with frames
          note={
            <>
              <span className="block text-balance">None waiting. New ones come while the camera runs.</span>
              <span className={`mt-1 block text-balance ${WIDE}`}>
                <Purpose kind="shelf" training={trainingOn(did)} />
              </span>
            </>
          }
          className={grey}
          aria-busy={old || undefined}
        >
          {mine && <p className="text-note text-[var(--text-muted)]">{mine}</p>}
        </Card>
      </div>
    );
  }

  const training = trainingOn(did);
  const half = halfText(jobs, training);
  const towards = half ? towardsText(did) : null;
  const mine = mineText(did);
  // a photo that does not load leaves no empty place
  const pictured = photo !== null && !(photo && image === "failed");
  // a day of the shelf is named under its photo; without one it is named above Start
  const first = firstText(job, pictured);
  const day = job.kind === "shelf"; // on a phone nothing is started, and a day alone says nothing there
  const words = `${WORDS} ${pictured ? BESIDE : WIDE}`;
  return (
    <div className="space-y-2">
      {problem}
      <Card data-frames-card flush className={`overflow-hidden ${grey}`} aria-busy={old || undefined}>
        <div className={`p-5 ${pictured ? "grid gap-x-6 gap-y-4 md:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] md:items-center" : ""}`}>
          {pictured && (
            <figure className="min-w-0 max-md:hidden">
              <div data-next-photo className="aspect-video overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)]">
                {photo ? (
                  <BoxedPhoto
                    url={photo.url}
                    linkAt={photo.at}
                    label="The next shelf photo to label"
                    layers={[]}
                    focus={photo.shelf}
                    fill
                    className="h-full w-full"
                    loading={<Skeleton className="h-full w-full" />}
                    failed={null}
                  />
                ) : (
                  <Skeleton className="h-full w-full" />
                )}
              </div>
              {!firstText(job) && <figcaption className="pt-1.5 text-body font-medium text-[var(--text-primary)]">{jobTitle(job)}</figcaption>}
            </figure>
          )}
          <div className="min-w-0 space-y-1">
            <h2 className="text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{framesTitle(jobs.reduce((n, j) => n + j.frames, 0))}</h2>
            <p data-kind-sentence className={words}>
              <Purpose kind={job.kind} training={training} />
            </p>
            {half && <p className={words}>{half}</p>}
            {towards && <p className={words}>{towards}</p>}
            <p className={words}>{eachText(job)}</p>
            <p data-first className={`flex flex-wrap items-center gap-2 pt-2 text-body font-medium text-[var(--text-primary)] empty:hidden ${day ? "max-md:pt-0" : ""}`}>
              {first && <span className={day ? "max-md:hidden" : ""}>{first}</span>}
              <JobChips job={job} />
            </p>
            <div className="pt-3 max-md:hidden">
              <Button kind="main" data-start="all" aria-disabled={old || undefined} onClick={() => onStart(job, true)} className="min-w-40 aria-disabled:cursor-not-allowed">
                Start <Kbd light>Enter</Kbd>
              </Button>
            </div>
            <p data-needs-computer className="pt-2 text-body font-medium text-[var(--text-primary)] md:hidden">
              Labelling needs a computer screen.
            </p>
            {mine && <p className="pt-2 text-note text-[var(--text-muted)]">{mine}</p>}
          </div>
        </div>
        {jobs.length > 1 && <JobList key={home.camera_id ?? ""} jobs={jobs} old={old} onStart={(j) => onStart(j, false)} />}
      </Card>
    </div>
  );
}

/** What a job is for. After a shelf day's, the way to where its labels turn into numbers. */
function Purpose({ kind, training }: { kind: ApiLabelJob["kind"]; training: boolean }) {
  return (
    <>
      {kindSentence(kind, training)}
      {kind === "shelf" && (
        <>
          {" "}
          <Link href="/model/" className={`whitespace-nowrap rounded-[3px] font-medium text-[var(--text-primary)] underline decoration-[var(--line)] underline-offset-4 transition-colors hover:decoration-[var(--text-primary)] ${FOCUS}`}>
            See the accuracy
          </Link>
        </>
      )}
    </>
  );
}
