"use client";

// A shelf photo with outlines drawn over it (SVG over the image, so nothing is re-encoded and the signed link stays in
// the browser). The product's card, the photos of a change, the alerts and the large view all draw with it.
// One product alone has the system's own mark: orange outlines and one tag with their number.

import React, { useCallback, useEffect, useState } from "react";
import { focusRegion, type Box, type Region } from "@/lib/frame-geometry";
import { cornerPaths, outlinePaths, overlap, photoRegion, tagPlace } from "@/lib/photo-marks";
import { heldPhoto, photoOf, readPhoto, type LoadedPhoto } from "@/lib/photo-store";

/** One product's outlines and their colour. */
export interface PhotoLayer {
  name: string;
  /** null: the system's own mark, for one product alone. */
  color: string | null;
  boxes: Box[];
}

/** The outlines of one product alone. */
export const oneLayer = (name: string, boxes: Box[]): PhotoLayer[] => [{ name, color: null, boxes }];

/** The photo and its real size. Once it is there, a newer link to it changes nothing. linkAt: when the link was read; a
 * photo that did not load is asked for again with every newer link, even when it is the same words. */
export function usePhoto(url: string | null | undefined, linkAt = 0): "loading" | "failed" | LoadedPhoto {
  const [got, setGot] = useState<{ url: string; linkAt: number; photo: LoadedPhoto | null } | null>(() => {
    const photo = url ? heldPhoto(url) : null;
    return photo && url ? { url, linkAt, photo } : null;
  });
  const same = got !== null && Boolean(url) && photoOf(got.url) === photoOf(url ?? "");
  const settled = same && (got.photo !== null || (got.url === url && got.linkAt === linkAt));
  useEffect(() => {
    if (settled || !url) return;
    let alive = true;
    readPhoto(url).then(
      (photo) => alive && setGot({ url, linkAt, photo }),
      () => alive && setGot({ url, linkAt, photo: null })
    );
    return () => {
      alive = false;
    };
  }, [url, linkAt, settled]);
  if (!settled) return "loading";
  return got.photo ?? "failed";
}

interface BoxedPhotoProps {
  url: string;
  /** When the link was read, in ms: with a newer one a photo that did not load is asked for again. */
  linkAt?: number;
  /** Read aloud in place of the picture. */
  label: string;
  layers: PhotoLayer[];
  /** The part of the photo to show is the part around these boxes; the whole photo without them. */
  focus?: Box[];
  /** Closer in, for the few units of one product. */
  close?: boolean;
  /** The part to show has the shape of the drawing's place; without it, that of the photo. */
  fill?: boolean;
  /** A tag says how many units are outlined. Only where one product is outlined. */
  numbered?: boolean;
  /** The product was looked for and none stood there: where its units stand in the other photo of the change. */
  gone?: Box[];
  /** Size of the drawing. */
  className?: string;
  /** Shown while the photo is on its way, and when it did not load. */
  loading: React.ReactNode;
  failed: React.ReactNode;
}

/** The size of a drawing on the screen, for lines and tags that keep theirs. */
function useSize(): [{ w: number; h: number } | null, (node: Element | null) => (() => void) | undefined] {
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const ref = useCallback((node: Element | null) => {
    if (!node) return;
    const measure = () => {
      const { width, height } = node.getBoundingClientRect();
      if (width && height) setSize((s) => (s && s.w === width && s.h === height ? s : { w: width, h: height }));
    };
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(node);
    return () => watch.disconnect();
  }, []);
  return [size, ref];
}

/** The hairline on both sides, without which an orange line is lost on an orange can. White in both themes: it lies on
 * the photo, not on the page. */
const HAIRLINE = "stroke-white/90";

/** The marks of one product. px: one pixel of the screen, in pixels of the photo. */
function Marks({ boxes, gone, numbered, view, px, wide }: { boxes: Box[]; gone: Box[]; numbered: boolean; view: Region; px: number; wide: number }) {
  const none = boxes.length === 0;
  const grow = 1.5 * px;
  const small = boxes.some(([, , w, h]) => Math.min(w, h) < 50 * px);
  const corners = none ? cornerPaths(gone, grow) : null;
  const paths = corners ? corners.paths : outlinePaths(boxes, grow, (small ? 1.5 : 3) * px);
  const scale = (wide < 125 ? 0.62 : wide < 240 ? 0.74 : 1) * px;
  const digits = String(boxes.length);
  const [w, h] = [(14 + 10 * digits.length) * scale, 24 * scale];
  const places = corners ? corners.places : boxes;
  if (places.length === 0) return null;
  const tag = tagPlace(places, view, w, h, grow);
  return (
    <>
      {/* every hairline first: it must not lie over another unit's line */}
      {paths.map((d, i) => (
        <path key={`h${i}`} d={d} fill="none" strokeWidth={4 * px} className={HAIRLINE} />
      ))}
      {paths.map((d, i) => (
        <path key={i} d={d} fill="none" strokeWidth={2 * px} strokeLinecap="square" stroke={none ? "var(--gone)" : "var(--mark)"} />
      ))}
      {numbered && (
        <g data-count-tag={boxes.length}>
          <rect x={tag.x} y={tag.y} width={w} height={h} rx={2 * scale} fill={none ? "var(--gone)" : "var(--cta-bg)"} strokeWidth={px} className={HAIRLINE} />
          <text x={tag.x + w / 2} y={tag.y + h / 2 + 5.7 * scale} fontSize={16 * scale} fontWeight={700} textAnchor="middle" fill="#FFFFFF">
            {digits}
          </text>
        </g>
      )}
    </>
  );
}

export function BoxedPhoto({ url, linkAt, label, layers, focus = [], close = false, fill = false, numbered = false, gone = [], className = "", loading, failed }: BoxedPhotoProps) {
  const photo = usePhoto(url, linkAt);
  const [size, measured] = useSize();
  if (photo === "loading") return <>{loading}</>;
  if (photo === "failed") return <>{failed}</>;
  const view = fill && size ? photoRegion(focus, photo.w, photo.h, size.w / size.h) : focusRegion(focus, photo.w, photo.h, close);
  const scale = size ? Math.min(size.w / view.w, size.h / view.h) : null;
  // a place of another shape shows more of the photo than the part asked for: the tag may use that room
  const shown = size && scale ? overlap(view, size.w / scale, size.h / scale, photo, !fill) : view;
  return (
    <svg
      ref={measured}
      data-photo
      viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
      // over the whole screen the part to show stands at the top and the photo goes on under it: on a phone it had black over it
      preserveAspectRatio={fill ? "xMidYMid meet" : "xMidYMin meet"}
      className={`block ${className}`}
      role="img"
      aria-label={label}
    >
      <image href={photo.url} x={0} y={0} width={photo.w} height={photo.h} />
      {layers.map((layer) => (
        <g key={layer.name}>
          {layer.color === null && scale && (
            <Marks boxes={layer.boxes} gone={gone} numbered={numbered} view={shown} px={1 / scale} wide={view.w * scale} />
          )}
          {/* a unit's own box: what is drawn in a colour of the legend, and what says where the unit is */}
          {layer.boxes.map(([x, y, w, h], i) => (
            <rect key={i} data-box x={x} y={y} width={w} height={h} fill="none" stroke={layer.color ?? "none"} strokeWidth={2} vectorEffect="non-scaling-stroke" />
          ))}
        </g>
      ))}
    </svg>
  );
}
