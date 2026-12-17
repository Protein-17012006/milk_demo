"use client";

import React, { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import {
  ALL_STORES_LABEL,
  TIMEFRAME_OPTIONS,
  type TimeframeOption,
  type CategoryOption,
} from "@/lib/reports-ui";
import { ALL_CATEGORIES } from "@/lib/category-ui";

interface FilterBarProps {
  timeframe: TimeframeOption;
  store: string;
  category: CategoryOption;
  /** "All Categories" and the SKU Master categories the products carry (category-ui.categoryOptionsFrom). */
  categoryOptions: CategoryOption[];
  storeOptions?: string[];
  /** False when there is a single store: a filter with one choice filters nothing. */
  showStore: boolean;
  onTimeframeChange: (value: TimeframeOption) => void;
  onStoreChange: (value: string) => void;
  onCategoryChange: (value: CategoryOption) => void;
}

interface FilterDropdownProps<T extends string> {
  label: string;
  value: T;
  options: T[];
  onChange: (value: T) => void;
}

function FilterDropdown<T extends string>({
  label,
  value,
  options,
  onChange,
}: FilterDropdownProps<T>) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutsideClick(e: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    }
    if (open) {
      document.addEventListener("mousedown", handleOutsideClick);
    }
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [open]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="listbox"
        className="flex h-10 w-full items-center justify-between rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3.5 text-[13.5px] font-medium tracking-[-0.01em] text-[var(--text-primary)] transition-colors hover:border-[var(--text-muted)] focus:border-[var(--text-muted)] focus:outline-none cursor-pointer"
      >
        <span className="truncate">
          <span className="text-[var(--text-muted)]">{label}: </span>
          <span className="text-[var(--text-primary)]">{value}</span>
        </span>
        {/* Small solid downward triangle */}
        <svg
          width="10"
          height="6"
          viewBox="0 0 10 6"
          fill="none"
          aria-hidden="true"
          className={`ml-2 shrink-0 text-[var(--text-secondary)] transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
        >
          <path d="M5 6L0.669873 0.75L9.33013 0.75L5 6Z" fill="currentColor" />
        </svg>
      </button>

      {open && (
        <ul
          role="listbox"
          className="absolute left-0 right-0 top-[calc(100%+6px)] z-30 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-1.5 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:shadow-[0_12px_32px_rgba(0,0,0,0.45)]"
        >
          {options.map((opt) => {
            const selected = opt === value;
            return (
              <li key={opt}>
                <button
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onClick={() => {
                    onChange(opt);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13.5px] transition-colors cursor-pointer ${
                    selected
                      ? "bg-[var(--cta-soft-bg)] font-medium text-[var(--cta-soft-text)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <span>{opt}</span>
                  {selected && <Check className="h-3.5 w-3.5 shrink-0" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export function FilterBar({
  timeframe,
  store,
  category,
  categoryOptions,
  storeOptions,
  showStore,
  onTimeframeChange,
  onStoreChange,
  onCategoryChange,
}: FilterBarProps) {
  return (
    <>
    <div className={`grid grid-cols-1 gap-3 ${showStore ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
      <FilterDropdown
        label="Timeframe"
        value={timeframe}
        options={TIMEFRAME_OPTIONS}
        onChange={onTimeframeChange}
      />
      {showStore && (
        <FilterDropdown
          label="Store"
          value={store}
          options={storeOptions && storeOptions.length > 0 ? storeOptions : [ALL_STORES_LABEL]}
          onChange={onStoreChange}
        />
      )}
      <FilterDropdown
        label="Category"
        value={category}
        options={categoryOptions.length > 0 ? categoryOptions : [ALL_CATEGORIES]}
        onChange={onCategoryChange}
      />
    </div>
    {timeframe.includes("cycle") && (
      <p data-cycle-note className="mt-1.5 px-1 text-[11.5px] leading-[1.4] text-[var(--text-muted)]">
        One cycle is two weeks, the period Datagent measures over.
      </p>
    )}
    </>
  );
}
