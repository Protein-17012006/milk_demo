"use client";

import { type CategoryColumns } from "@/lib/products-ui";
import { Skeleton } from "@/components/ui/Skeleton";

/** A row while the first read is on its way: skeleton cells on the columns the table header shows. */
export function ProductRowSkeleton({ columns }: { columns: CategoryColumns }) {
  return (
    <div
      aria-hidden="true"
      className="flex h-[68px] items-center rounded-[10px] border border-[#EFF0F6] bg-white px-[16px]"
    >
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
      {columns.skuCode && (
        <div className="w-[152px] shrink-0 pr-[12px]">
          <Skeleton className="h-[12px] w-[108px]" />
        </div>
      )}
      <div className="w-[140px] shrink-0 pr-[12px]">
        <div className="flex flex-col gap-1.5">
          <Skeleton className="h-[12px] w-[56px]" />
          <Skeleton className="h-[5px] w-[96px] rounded-full" />
        </div>
      </div>
      {columns.confidence && (
        <div className="w-[140px] shrink-0 pr-[12px]">
          <Skeleton className="h-[22px] w-[64px] rounded-full" />
        </div>
      )}
      {columns.stores && (
        <div className="w-[128px] shrink-0 pr-[12px]">
          <Skeleton className="h-[12px] w-[60px]" />
        </div>
      )}
      <div className="flex w-[64px] shrink-0 justify-end">
        <Skeleton className="h-[28px] w-[54px] rounded-[6px]" />
      </div>
    </div>
  );
}
