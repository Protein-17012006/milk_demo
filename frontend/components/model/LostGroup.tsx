"use client";

// One group of lost units: the photo of its worst place, how many of 100, a sentence, its days and its places.

import React from "react";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";
import type { ApiLostGroup, ApiModelPage } from "@/lib/api-types";
import { captionText, groupBig, groupText, groupTitle, seeText } from "@/lib/model-groups";
import { dayText } from "@/lib/time";
import { DayColumns } from "./DayColumns";
import { MarkedPhoto } from "./MarkedPhoto";
import { NoData } from "./NoData";
import { useOpenPhotos } from "./photos-context";

/** The part of the frame around the unit, in frame pixels, and its width over its height. */
const CROP = { size: 260, ratio: 260 / 188 };

export function LostGroup({ group, page, among }: { group: ApiLostGroup; page: ApiModelPage; among: string[] }) {
  const open = useOpenPhotos();
  const names = page.sku_names;
  const title = groupTitle(group, names, among);
  const text = groupText(group);
  const caption = captionText(group);
  const picture = group.picture;
  const filter = { group: group.key, kind: "lost" as const };
  const see = () => open(picture ? { ...filter, start: { photo: picture.photo, x: picture.x, y: picture.y } } : filter);
  return (
    <li
      data-model-group={group.key}
      className="grid min-w-0 content-start gap-y-1.5 max-lg:grid-cols-[116px_minmax(0,1fr)] max-lg:gap-x-3 max-lg:border-b max-lg:border-[var(--border-subtle)] max-lg:pb-4 max-lg:last:border-b-0 max-lg:last:pb-0 lg:row-span-5 lg:grid-rows-subgrid"
    >
      <figure className="min-w-0 max-lg:row-span-4">
        {picture ? (
          // the crop keeps its shape; a wider column trims it evenly at top and bottom, so the mark stays on its unit
          <div className="relative overflow-hidden rounded-lg xl:h-[150px]">
            <div className="xl:absolute xl:inset-x-0 xl:top-1/2 xl:-translate-y-1/2">
              <MarkedPhoto
                url={picture.url}
                alt={`${title}: the shelf around one such unit, ${dayText(picture.taken_at)}`}
                marks={[{ x: picture.x, y: picture.y, result: group.key === "something_else" ? "wrong_name" : "missed", sku: group.sku }]}
                around={[{ x: picture.x, y: picture.y }]}
                size={CROP.size}
                ratio={CROP.ratio}
                names={names}
              />
            </div>
            <button type="button" onClick={see} aria-label={`${title}. ${seeText(group)}`} className={`absolute inset-0 z-10 cursor-pointer rounded-lg hover:bg-white/10 ${FOCUS_INSIDE}`} />
          </div>
        ) : (
          <NoData>No picture yet.</NoData>
        )}
        <figcaption className="mt-1 xl:line-clamp-2 text-note text-[var(--text-muted)] max-lg:hidden">{caption}</figcaption>
      </figure>
      <h3 className="flex items-baseline gap-x-2">
        <span className="text-number font-semibold tabular-nums text-[var(--text-primary)]">{groupBig(group)}</span>
        <span className="min-w-0 text-title font-medium text-[var(--text-primary)]">{title}</span>
      </h3>
      <p className="text-body text-[var(--text-secondary)]">
        <span className="max-lg:hidden">{text.long}</span>
        <span className="lg:hidden">{text.short}</span>
      </p>
      <DayColumns group={group} title={title} onOpen={(day) => open({ ...filter, day, version: page.live_version ?? undefined })} />
      <Button kind="words" data-model-see className="justify-self-start text-left" onClick={see}>
        {seeText(group)} ›
      </Button>
    </li>
  );
}
