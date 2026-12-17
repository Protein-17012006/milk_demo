"use client";

import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

interface ToolbarDropdownProps<T extends string> {
  label: string;
  value: T;
  options: T[];
  onChange: (val: T) => void;
}

export function ToolbarDropdown<T extends string>({
  label,
  value,
  options,
  onChange,
}: ToolbarDropdownProps<T>) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    if (open) document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="listbox"
        className="flex h-9 items-center gap-[6px] rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] pl-3 pr-2.5 text-[12.5px] transition-colors hover:border-[var(--text-muted)] cursor-pointer"
      >
        <span className="font-normal text-[var(--text-muted)]">{label}</span>
        <span className="font-medium text-[var(--text-primary)] whitespace-nowrap">
          {value}
        </span>
        <ChevronDown
          className={`h-[14px] w-[14px] shrink-0 text-[var(--text-muted)] transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
          strokeWidth={1.8}
        />
      </button>

      {open && (
        <ul
          role="listbox"
          className="absolute right-0 top-[calc(100%+6px)] z-30 min-w-[200px] rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] p-1 shadow-[0_8px_24px_rgba(0,0,0,0.12)] dark:shadow-[0_10px_28px_rgba(0,0,0,0.45)]"
        >
          {options.map((opt) => {
            const active = opt === value;
            return (
              <li key={opt}>
                <button
                  type="button"
                  role="option"
                  aria-selected={active}
                  onClick={() => {
                    onChange(opt);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-[12.5px] transition-colors cursor-pointer ${
                    active
                      ? "bg-[var(--cta-soft-bg)] font-medium text-[var(--cta-soft-text)]"
                      : "text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                  }`}
                >
                  <span className="whitespace-nowrap">{opt}</span>
                  {active && <Check className="h-3.5 w-3.5 shrink-0" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
