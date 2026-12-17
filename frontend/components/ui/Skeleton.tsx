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

/** Chart body skeleton with faint grid lines and animated bar/area silhouette. */
export function SkeletonChart({
  heightClass = "h-[170px]",
  variant = "area",
}: {
  heightClass?: string;
  variant?: "area" | "bars";
}) {
  const barHeights = [38, 62, 48, 76, 54, 84, 66, 72, 45, 58];
  return (
    <div
      aria-hidden="true"
      className={`relative flex w-full flex-col justify-end overflow-hidden rounded-[10px] ${heightClass}`}
    >
      {/* Subtle horizontal guide lines */}
      <div className="pointer-events-none absolute inset-0 flex flex-col justify-between py-2">
        <div className="h-px w-full bg-[var(--border-subtle)]" />
        <div className="h-px w-full bg-[var(--border-subtle)]" />
        <div className="h-px w-full bg-[var(--border-subtle)]" />
        <div className="h-px w-full bg-[var(--border-subtle)]" />
      </div>

      {variant === "bars" ? (
        <div className="relative z-10 flex h-full items-end justify-between gap-2.5 px-3 pt-4 pb-6">
          {barHeights.map((pct, i) => (
            <div key={i} className="flex h-full flex-1 flex-col items-center justify-end gap-2">
              <div
                style={{ height: `${pct}%` }}
                className="skeleton-shimmer w-full max-w-[18px] rounded-full"
              />
              <Skeleton className="h-2.5 w-6 rounded-[4px]" />
            </div>
          ))}
        </div>
      ) : (
        <div className="relative z-10 flex h-full flex-col justify-between gap-3 pt-1">
          <Skeleton className="w-full flex-1 rounded-[10px]" />
          <div className="flex justify-between px-1">
            <Skeleton className="h-2.5 w-10" />
            <Skeleton className="h-2.5 w-10" />
            <Skeleton className="h-2.5 w-10" />
            <Skeleton className="h-2.5 w-10" />
          </div>
        </div>
      )}
    </div>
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

/** Matches ProductGroupRow / ProductRow layout in CategoryProductsView. */
export function SkeletonProductRow() {
  return (
    <div
      aria-hidden="true"
      className="flex h-[68px] items-center rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-[16px]"
    >
      <div className="w-[32px] shrink-0">
        <Skeleton className="h-[16px] w-[16px] rounded-[4px]" />
      </div>
      <div className="flex flex-[2.4] min-w-[240px] items-center gap-[12px] pr-[12px]">
        <Skeleton className="h-[40px] w-[40px] shrink-0 rounded-[8px]" />
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <Skeleton className="h-[13px] w-[65%]" />
          <Skeleton className="h-[11px] w-[40%]" />
        </div>
      </div>
      <div className="w-[126px] shrink-0 pr-[12px]">
        <Skeleton className="h-[22px] w-[72px] rounded-full" />
      </div>
      <div className="w-[82px] shrink-0 pr-[12px]">
        <Skeleton className="h-[12px] w-[52px]" />
      </div>
      <div className="w-[152px] shrink-0 pr-[12px]">
        <Skeleton className="h-[12px] w-[108px]" />
      </div>
      <div className="w-[140px] shrink-0 pr-[12px]">
        <div className="flex flex-col gap-1.5">
          <Skeleton className="h-[12px] w-[56px]" />
          <Skeleton className="h-[5px] w-[96px] rounded-full" />
        </div>
      </div>
      <div className="w-[140px] shrink-0 pr-[12px]">
        <Skeleton className="h-[22px] w-[64px] rounded-full" />
      </div>
      <div className="w-[128px] shrink-0 pr-[12px]">
        <Skeleton className="h-[12px] w-[60px]" />
      </div>
      <div className="flex w-[90px] shrink-0 justify-end">
        <Skeleton className="h-[28px] w-[54px] rounded-[6px]" />
      </div>
    </div>
  );
}
