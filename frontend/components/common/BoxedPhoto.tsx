"use client";

// A shelf photo with outlines drawn over it (SVG over the image, so nothing is re-encoded and the signed link stays in
// the browser). The product's card, the check of readings, the photos of a change and the large view all draw with it.

import React, { useEffect, useState } from "react";
import { focusRegion, type Box } from "@/lib/frame-geometry";
import { FRAME_COLORS } from "@/lib/shelf-now";

/** One product's outlines and their colour. */
export interface PhotoLayer {
  name: string;
  color: string;
  boxes: Box[];
}

/** The outlines of one product alone. */
export const oneLayer = (name: string, boxes: Box[]): PhotoLayer[] => [{ name, color: FRAME_COLORS[0], boxes }];

/** The link without its signature: the same photo is signed anew with every answer of the API. */
const photoOf = (url: string) => url.split("?")[0];

type Loaded = { url: string; w: number; h: number; failed: boolean };

/** The photo and its real size, learnt from the image itself. Once it is there, a newer link to it changes nothing. */
function useLoaded(url: string): "loading" | "failed" | Loaded {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const same = loaded !== null && photoOf(loaded.url) === photoOf(url);
  const settled = same && (!loaded.failed || loaded.url === url);
  useEffect(() => {
    if (settled) return;
    let alive = true;
    const img = new window.Image();
    img.onload = () => alive && setLoaded({ url, w: img.naturalWidth, h: img.naturalHeight, failed: false });
    img.onerror = () => alive && setLoaded({ url, w: 0, h: 0, failed: true });
    img.src = url;
    return () => {
      alive = false;
    };
  }, [url, settled]);
  if (!settled) return "loading";
  return loaded.failed ? "failed" : loaded;
}

interface BoxedPhotoProps {
  url: string;
  /** Read aloud in place of the picture. */
  label: string;
  layers: PhotoLayer[];
  /** The part of the photo to show is the part around these boxes; the whole photo without them. */
  focus?: Box[];
  /** Closer in, for the few units of one product. */
  close?: boolean;
  /** Counts the units: 1, 2, 3 on the outlines. Only where one product is outlined. */
  numbered?: boolean;
  /** Size of the drawing. */
  className?: string;
  /** Shown while the photo is on its way, and when it did not load. */
  loading: React.ReactNode;
  failed: React.ReactNode;
}

export function BoxedPhoto({ url, label, layers, focus = [], close = false, numbered = false, className = "", loading, failed }: BoxedPhotoProps) {
  const photo = useLoaded(url);
  if (photo === "loading") return <>{loading}</>;
  if (photo === "failed") return <>{failed}</>;
  const view = focusRegion(focus, photo.w, photo.h, close);
  const digit = view.w / 45;
  return (
    <svg
      data-photo
      viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
      preserveAspectRatio="xMidYMid meet"
      className={`block ${className}`}
      role="img"
      aria-label={label}
    >
      <image href={photo.url} x={0} y={0} width={photo.w} height={photo.h} />
      {layers.map((layer) =>
        layer.boxes.map(([x, y, w, h], i) => (
          <g key={`${layer.name}-${i}-${x}-${y}`}>
            <rect data-box x={x} y={y} width={w} height={h} fill="none" stroke={layer.color} strokeWidth={2} vectorEffect="non-scaling-stroke" />
            {numbered && (
              <text
                x={x}
                y={Math.max(y - digit * 0.3, digit)}
                fontSize={digit}
                fontWeight={700}
                fill={layer.color}
                stroke="#FFFFFF"
                strokeWidth={digit / 6}
                paintOrder="stroke"
              >
                {i + 1}
              </text>
            )}
          </g>
        ))
      )}
    </svg>
  );
}
