"use client";

import React, { useCallback, useState } from "react";
import Image from "next/image";
import { Check } from "lucide-react";
import type { ApiStudioFrame, ApiStudioProduct } from "@/lib/api";
import { FLAVOUR_KEYS } from "@/lib/audit-labeling";
import { productThumbnail } from "@/lib/product-thumbnail";

/** What the answers that are not a product are called on the page. */
const SPECIAL_NAMES: Record<string, string> = {
  not_ours: "Not our product",
  not_goods: "Not a product at all",
  cant_tell: "Can't tell",
};
const SPECIAL_COLORS: Record<string, string> = { not_ours: "#7C3AED", not_goods: "#6B7280", cant_tell: "#9CA3AF" };
// one green for any product, with a tick at the box: no colour has to stand for a flavour (violet is "not our product",
// orange "needs you")
const GREEN = "#22C55E";

/** Names, colours and pictures of the answers of one frame, from what the server sent. */
export interface Catalog {
  products: ApiStudioProduct[];
  name(answer: string | null): string;
  color(answer: string | null): string;
  image(label: string): string;
  /** The name of a "flavour not visible" mark of these look-alikes. */
  groupName(lookAlikes: string[] | undefined): string;
}

export function catalogOf(frame: ApiStudioFrame): Catalog {
  const byLabel = new Map(frame.products.map((p) => [p.label, p]));
  const choices = new Map(frame.sku_choices.map((c) => [c.label, c.name]));
  return {
    products: frame.products,
    name: (answer) =>
      answer === null ? "" : SPECIAL_NAMES[answer] ?? byLabel.get(answer)?.name ?? choices.get(answer) ?? answer,
    color: (answer) => (answer === null ? "#9CA3AF" : SPECIAL_COLORS[answer] ?? GREEN),
    image: (label) => productThumbnail(byLabel.get(label)?.image_url),
    groupName: (lookAlikes) =>
      frame.missed_groups?.find((g) => g.look_alikes.join() === lookAlikes?.join())?.name ?? "Flavour not visible",
  };
}

export function Kbd({ children, light = false }: { children: React.ReactNode; light?: boolean }) {
  return (
    <kbd
      className={`inline-block min-w-[20px] rounded-[5px] border border-b-2 px-[5px] text-center font-sans text-[11px] font-medium leading-4 ${
        light
          ? "border-white/40 bg-white/15 text-white"
          : "border-[var(--border-strong)] bg-[var(--surface-subtle)] text-[var(--text-primary)]"
      }`}
    >
      {children}
    </kbd>
  );
}

interface ProductPickerProps {
  catalog: Catalog;
  /** Labels shown as picture buttons, in key order (a spot's look-alikes). */
  group: string[];
  /** Show the keys Q W E … on the picture buttons (they answer the active spot). */
  withKeys: boolean;
  /** The answer the spot has now, if any. */
  selected: string | null;
  onPick(label: string): void;
  /** Start with the full list open (nothing to show as picture buttons). */
  listOpen?: boolean;
}

/** Picture buttons for a spot's look-alike group, and "Other product…" with every product and a filter box. */
export function ProductPicker({ catalog, group, withKeys, selected, onPick, listOpen = false }: ProductPickerProps) {
  const [open, setOpen] = useState(listOpen);
  const [filter, setFilter] = useState("");
  // the list opens below the fold of the panel: bring it into view once, when it opens
  const showList = useCallback((el: HTMLDivElement | null) => el?.scrollIntoView({ block: "nearest" }), []);
  const words = filter.trim().toLowerCase();
  const listed = catalog.products.filter(
    (p) => !words || p.name.toLowerCase().includes(words) || p.label.toLowerCase().includes(words)
  );

  return (
    <div data-product-picker className="flex flex-col gap-[7px]">
      {group.length > 0 && (
        <div className="grid grid-cols-3 gap-[7px]">
          {group.map((label, i) => {
            const on = selected === label;
            const color = catalog.color(label);
            return (
              <button
                key={label}
                type="button"
                data-pick={label}
                onClick={() => onPick(label)}
                title={catalog.name(label)}
                className={`relative flex cursor-pointer flex-col items-center gap-1 rounded-xl border-[1.5px] px-1 pb-1.5 pt-[7px] text-[var(--text-primary)] transition-colors ${
                  on
                    ? "bg-[var(--cta-soft-bg)]"
                    : "border-[var(--border-subtle)] bg-[var(--canvas-bg)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-subtle)]"
                }`}
                style={on ? { borderColor: color, boxShadow: `inset 0 0 0 1.5px ${color}` } : undefined}
              >
                {on && <Check aria-hidden="true" className="absolute right-1.5 top-1.5 h-3.5 w-3.5" style={{ color }} strokeWidth={3} />}
                {withKeys && FLAVOUR_KEYS[i] && (
                  <span className="absolute left-[5px] top-[5px]">
                    <Kbd>{FLAVOUR_KEYS[i].toUpperCase()}</Kbd>
                  </span>
                )}
                <Image src={catalog.image(label)} alt="" width={58} height={58} className="h-[58px] w-[58px] object-contain" />
                <span className="line-clamp-2 text-center text-[12px] font-medium leading-[1.2] text-[var(--text-primary)]">
                  {catalog.name(label)}
                </span>
              </button>
            );
          })}
        </div>
      )}
      <button
        type="button"
        data-other-product
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="w-full cursor-pointer rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 py-2 text-left text-[12.5px] font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--text-muted)] hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)]"
      >
        {open ? "Hide the product list" : "Other product…"}
      </button>
      {open && (
        <div
          ref={showList}
          className="flex flex-col gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-2"
        >
          <input
            aria-label="Filter products"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") setOpen(false);
            }}
            placeholder="Type to filter…"
            autoFocus
            className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-2.5 text-[12.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--text-muted)] focus:outline-none"
          />
          <ul className="flex max-h-[220px] flex-col gap-0.5 overflow-y-auto">
            {listed.length === 0 && <li className="px-1.5 py-1 text-[12px] text-[var(--text-muted)]">No product matches.</li>}
            {listed.map((p) => (
              <li key={p.label}>
                <button
                  type="button"
                  data-pick={p.label}
                  onClick={() => onPick(p.label)}
                  className={`flex w-full cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-left text-[12.5px] transition-colors ${
                    selected === p.label
                      ? "bg-[var(--cta-soft-bg)] font-medium text-[var(--cta-soft-text)]"
                      : "text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                  }`}
                >
                  <Image src={catalog.image(p.label)} alt="" width={28} height={28} className="h-7 w-7 shrink-0 object-contain" />
                  <span className="min-w-0 truncate">{p.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
