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
      {/* the line has the whole width: beside the button it would break on a phone */}
      <header className="flex flex-wrap items-center justify-between gap-x-4">
        {/* as high as the button, so the title stands at the same place on a page without one */}
        <h1 className="flex min-h-9 min-w-0 items-center text-page font-medium tracking-[-0.02em] text-[var(--text-primary)] max-md:min-h-10">
          {title}
        </h1>
        {action && <div className="ml-auto shrink-0">{action}</div>}
        {line && <div className="basis-full">{line}</div>}
      </header>
      {children}
    </div>
  );
}
