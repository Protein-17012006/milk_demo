// The frame of every signed-in page: its title, the line under it, at most one button at the right, then its parts.

import React from "react";

interface PageProps {
  title: string;
  /** Under the title: how old the numbers are, on the pages that show stock. */
  line?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
}

export function Page({ title, line, action, children }: PageProps) {
  return (
    <div className="mx-auto w-full max-w-[1200px] space-y-5 px-5 py-7 md:px-8">
      <header className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-page font-medium tracking-[-0.02em] text-[var(--text-primary)]">{title}</h1>
          {line}
        </div>
        {action && <div className="shrink-0">{action}</div>}
      </header>
      {children}
    </div>
  );
}
