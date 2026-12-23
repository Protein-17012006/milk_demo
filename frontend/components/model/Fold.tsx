"use client";

// A row of the Model page that opens: a button with the title; what is folded away is not in the page until then.

import React, { useState } from "react";
import { ChevronRight } from "lucide-react";
import { FOCUS_INSIDE } from "@/components/ui/Button";

interface FoldProps {
  title: React.ReactNode;
  /** Small words after the title, shown open or closed. */
  note?: React.ReactNode;
  /** Open until the person says otherwise: something in it needs them. */
  standOpen?: boolean;
  children: React.ReactNode;
}

export function Fold({ title, note, standOpen = false, children }: FoldProps) {
  const [picked, setPicked] = useState<boolean | null>(null);
  const open = picked ?? standOpen;
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setPicked(!open)}
        className={`flex min-h-10 w-full cursor-pointer items-center gap-x-2 rounded-lg py-1.5 text-left text-body font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
      >
        <ChevronRight
          aria-hidden="true"
          className={`h-4 w-4 shrink-0 text-[var(--text-muted)] transition-transform ${open ? "rotate-90" : ""}`}
          strokeWidth={1.9}
        />
        <span>
          {title}
          {note && <span className="font-normal text-[var(--text-secondary)]">{note}</span>}
        </span>
      </button>
      {open && <div className="pb-2 pt-1">{children}</div>}
    </div>
  );
}
