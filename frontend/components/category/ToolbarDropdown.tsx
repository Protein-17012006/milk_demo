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
        className="flex h-[36px] items-center gap-[6px] rounded-[8px] border border-[#E5E7EB] bg-white pl-[12px] pr-[10px] text-[12px] transition-colors hover:border-[#D1D5DB] cursor-pointer"
      >
        <span className="font-normal text-[#6B7280]">{label}</span>
        <span className="font-semibold text-[#111827] whitespace-nowrap">
          {value}
        </span>
        <ChevronDown
          className={`h-[14px] w-[14px] shrink-0 text-[#6B7280] transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
          strokeWidth={1.8}
        />
      </button>

      {open && (
        <ul
          role="listbox"
          className="absolute right-0 top-[42px] z-30 min-w-[200px] rounded-[10px] border border-[#E5E7EB] bg-white p-1 shadow-[0_8px_22px_rgba(0,0,0,0.08)]"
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
                  className={`flex w-full items-center justify-between gap-3 rounded-[7px] px-2.5 py-2 text-left text-[12.5px] transition-colors cursor-pointer ${
                    active
                      ? "bg-[#FFF5EC] font-semibold text-[#EE730A]"
                      : "text-[#111827] hover:bg-[#F7F8FA]"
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
