"use client";

// The Model page's shell (spec 2026-12-25-model-page-design): who may see it, the one read of GET /model/page, the top
// line, the order of the blocks and the photo window. Every block draws itself from that one answer.

import React, { Fragment, useMemo, useState } from "react";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { blockOrder, topLine, type ModelBlock, type PhotoFilter } from "@/lib/model-page";
import { storesStamp } from "@/lib/model-status";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { AllVersions } from "./AllVersions";
import { ByProduct } from "./ByProduct";
import { DayByDay } from "./DayByDay";
import { DownloadNumbers } from "./DownloadNumbers";
import { HowMeasured } from "./HowMeasured";
import { PhotoWindow } from "./PhotoWindow";
import { PhotosContext } from "./photos-context";
import { Questions } from "./Questions";
import { RelyOn } from "./RelyOn";
import { ScoreCard } from "./ScoreCard";
import { Signs } from "./Signs";
import { VersionBlock } from "./VersionBlock";

export function ModelView() {
  const { isLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const allowed = isApproved && hasGroup("team_admin", "field_team");
  const isAdmin = hasGroup("team_admin");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const now = useNow();

  const [camera, setCamera] = useState(""); // "": the one the API picks
  const [cameras, setCameras] = useState<string[]>([]); // kept, so the choice stays while another camera is read
  const [filter, setFilter] = useState<PhotoFilter | null>(null);

  // read again every five minutes, as often as the worker sends a photo
  const read = useRead(allowed ? `model|${camera}` : null, storesStamp(0, now), async () => {
    const page = await api.getModelPage(camera || undefined);
    setCameras(page.cameras);
    return page;
  });
  const page = read.data;

  if (!isLoading && !allowed) {
    return (
      <Page title="Model">
        <p data-model-denied className="text-body text-[var(--text-secondary)]">
          The Model page is for the team that runs the model. Log in with a team account to label frames and see how the model
          scores.
        </p>
      </Page>
    );
  }

  const line = page ? topLine(page, now, read.failed) : null;
  const blocks: Record<ModelBlock, React.ReactNode> | null = page
    ? {
        score: <ScoreCard page={page} unread={read.failed} />,
        days: <DayByDay page={page} />,
        rely: <RelyOn page={page} />,
        version: <VersionBlock page={page} isAdmin={isAdmin} send={api.requestModelVersion} onSent={read.reload} />,
      }
    : null;

  return (
    <Page
      title="Model"
      action={
        cameras.length > 1 && (
          <Select
            label="Camera"
            value={camera || page?.camera_id || cameras[0]}
            onChange={(value) => {
              setCamera(value);
              setFilter(null);
            }}
            options={cameras.map((id) => ({ value: id, label: id }))}
          />
        )
      }
      line={
        line && (
          <div data-model-line={line.old ? "old" : "fresh"} className="mt-1 flex flex-wrap items-baseline gap-x-4 text-body text-[var(--text-muted)]">
            <p>
              <span className={line.old ? "font-medium text-[var(--cta-soft-text)]" : ""}>{line.text}</span>
              {line.note && ` · ${line.note}`}
            </p>
            {line.more && <p>{line.more}</p>}
          </div>
        )
      }
    >
      {read.failed && <LoadFailed what="The model's numbers" onRetry={read.reload} busy={read.busy} />}
      {page && blocks && line ? (
        // keyed by camera: what stands open belongs to the camera it was opened on
        <PhotosContext.Provider key={page.camera_id} value={setFilter}>
          <Questions page={page} />
          {blockOrder(page.candidate).map((block) => (
            <Fragment key={block}>{blocks[block]}</Fragment>
          ))}
          <div className="divide-y divide-[var(--border-subtle)] border-y border-[var(--border-subtle)]">
            <ByProduct page={page} />
            <Signs page={page} counting={line.counting} />
            <AllVersions page={page} />
            <HowMeasured page={page} />
            <DownloadNumbers page={page} />
          </div>
          {filter && <PhotoWindow filter={filter} page={page} load={api.getModelPhotos} onClose={() => setFilter(null)} />}
        </PhotosContext.Provider>
      ) : (
        !read.failed && (
          <>
            <Skeleton className="h-[260px] w-full" />
            <Skeleton className="h-[260px] w-full" />
          </>
        )
      )}
    </Page>
  );
}
