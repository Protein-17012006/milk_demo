"use client";

// One day opened: missed and called something else by product, the readings, who labelled, its photos (3.4).

import React from "react";
import { Button } from "@/components/ui/Button";
import type { ApiModelDay, ApiModelPage } from "@/lib/api-types";
import { dayProductName, labelledText, productRows, readingsText } from "@/lib/model-days";
import type { PhotoFilter } from "@/lib/model-page";
import { dayText } from "@/lib/time";
import { useOpenPhotos } from "./photos-context";

const HEADS = ["Product", "On the shelf", "Missed", "Called something else"];
// middle: on a phone a number that opens photos is as high as a finger, the others stay level with it
const CELL = "py-1 pr-2 text-left align-middle md:pr-4";

export function DayDetails({ day, page }: { day: ApiModelDay; page: ApiModelPage }) {
  const open = useOpenPhotos();
  const rows = productRows(day);
  const among = page.products?.map((p) => p.sku) ?? Object.keys(page.sku_names);
  const count = (n: number, sku: string, kind: "missed" | "wrong_name", product: string) => {
    if (n === 0) return "0";
    const filter: PhotoFilter = { day: day.day, version: day.version, kind, sku };
    const what = kind === "missed" ? "missed" : "called something else";
    return (
      <Button kind="words" className="max-md:min-w-10" aria-label={`${n} ${what}, ${product}, ${dayText(day.day)}. See the photos`} onClick={() => open(filter)}>
        {n}
      </Button>
    );
  };
  return (
    <div data-model-day-open className="mb-2 flex flex-wrap items-start gap-x-8 gap-y-3 rounded-xl bg-[var(--surface-subtle)] px-3 py-3 md:px-4">
      {rows.length > 0 && (
        <table className="w-full max-w-[640px] flex-[1_1_100%] text-body tabular-nums lg:flex-[0_1_640px]">
          <thead>
            <tr className="border-b border-[var(--border-subtle)]">
              {HEADS.map((head) => (
                <th key={head} scope="col" className={`${CELL} text-note font-normal text-[var(--text-muted)]`}>
                  {head}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]">
            {rows.map((row) => {
              const product = dayProductName(row.sku, page.sku_names, among);
              return (
                <tr key={row.sku}>
                  <th scope="row" className={`${CELL} font-medium text-[var(--text-primary)]`}>
                    {product}
                  </th>
                  <td className={CELL}>{row.of}</td>
                  <td className={CELL}>{count(row.missed, row.sku, "missed", product)}</td>
                  <td className={CELL}>{count(row.wrong_name, row.sku, "wrong_name", product)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <div className="flex min-w-0 flex-[1_1_240px] flex-col items-start gap-2 text-body text-[var(--text-secondary)]">
        <p className="tabular-nums">{readingsText(day)}</p>
        {labelledText(day).map((line) => (
          <p key={line}>{line}</p>
        ))}
        {day.photos > 0 && (
          <Button size={32} onClick={() => open({ day: day.day, version: day.version })}>
            Open the {day.photos} {day.photos === 1 ? "photo" : "photos"}
          </Button>
        )}
      </div>
    </div>
  );
}
