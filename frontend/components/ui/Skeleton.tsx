"use client";

import React from "react";

interface SkeletonProps {
  className?: string;
  dark?: boolean;
}

/** Base shimmer skeleton block; pass Tailwind size/radius classes via `className`. */
export function Skeleton({ className = "", dark = false }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={`rounded-[6px] ${dark ? "skeleton-shimmer-dark" : "skeleton-shimmer"} ${className}`}
    />
  );
}

/** Dark full-screen image canvas skeleton for FrameViewer and the label studio (AuditLabeler's successor). */
export function SkeletonFrameCanvas() {
  return (
    <div
      aria-label="Loading frame"
      className="relative flex aspect-video w-full max-w-[920px] flex-col items-center justify-center overflow-hidden rounded-[12px] border border-white/10 bg-white/[0.04] p-6"
    >
      {/* .skeleton-shimmer-dark sets position: relative outside Tailwind's layers, which beats `absolute` on the same
          element (the shimmer was 0 x 0): the wrapper places it and the shimmer fills the wrapper. */}
      <div className="absolute inset-0 opacity-40">
        <Skeleton dark className="h-full w-full rounded-none" />
      </div>
      <div className="relative z-10 grid w-3/4 grid-cols-3 gap-4 opacity-50">
        <div className="h-20 rounded-[6px] border border-dashed border-white/25" />
        <div className="h-24 rounded-[6px] border border-dashed border-white/25" />
        <div className="h-16 rounded-[6px] border border-dashed border-white/25" />
      </div>
    </div>
  );
}
