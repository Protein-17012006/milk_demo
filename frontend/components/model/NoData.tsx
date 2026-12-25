// The place of something there is no data for yet: a dashed outline and words, never a 0.

import React from "react";

export function NoData({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <div data-model-no-data className={`rounded-xl border border-dashed border-[var(--border-strong)] px-4 py-6 text-center text-body text-[var(--text-muted)] ${className}`}>
      {children}
    </div>
  );
}
