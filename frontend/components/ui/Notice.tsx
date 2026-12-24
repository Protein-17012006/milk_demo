// A message that stays where the act was: a problem, something to look at, or plain news; and the one sentence for a
// part of a page that could not be read. It is flat: an edge and words, no ground of its own.

import React from "react";
import { Button } from "./Button";

const TONES = {
  problem: "border-[var(--danger-text)] text-[var(--danger-text)]",
  attention: "border-[var(--field)] text-[var(--text-primary)]",
  info: "border-[var(--steel)] text-[var(--text-secondary)]",
};

interface NoticeProps extends React.ComponentPropsWithRef<"div"> {
  tone?: keyof typeof TONES;
  action?: React.ReactNode;
}

export function Notice({ tone = "info", action, className = "", children, ...rest }: NoticeProps) {
  return (
    <div
      role={tone === "problem" ? "alert" : "status"}
      className={`flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-[1.5px] px-3.5 py-2.5 text-body ${TONES[tone]} ${className}`}
      {...rest}
    >
      <div className="min-w-0">{children}</div>
      {action}
    </div>
  );
}

interface LoadFailedProps {
  /** "The shelf", "The stores". Only the part that failed says so; the others stay. */
  what: string;
  onRetry: () => void;
  /** The new read is on its way. */
  busy?: boolean;
  className?: string;
}

export function LoadFailed({ what, onRetry, busy, className }: LoadFailedProps) {
  return (
    <Notice
      tone="attention"
      data-load-failed={what}
      className={className}
      action={
        <Button size={32} busy={busy} onClick={onRetry}>
          Try again
        </Button>
      }
    >
      {what} could not be loaded.
    </Notice>
  );
}
