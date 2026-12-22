// One block of a page: a rounded outline, a heading with an optional line under it, and one act at the right.

import React from "react";

interface CardProps extends Omit<React.ComponentPropsWithRef<"section">, "title"> {
  title?: React.ReactNode;
  /** Small words under the heading. */
  note?: React.ReactNode;
  action?: React.ReactNode;
  /** The content touches the outline: a list whose rows have their own padding. */
  flush?: boolean;
}

export function Card({ title, note, action, flush = false, className = "", children, ...rest }: CardProps) {
  const headed = Boolean(title || note || action);
  return (
    <section className={`rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] ${className}`} {...rest}>
      {headed && (
        <div className={`flex items-start justify-between gap-4 px-5 pt-4 ${flush ? "pb-3" : ""}`}>
          <div className="min-w-0">
            {title && <h2 className="text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{title}</h2>}
            {note && <div className="mt-0.5 text-body text-[var(--text-secondary)]">{note}</div>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      {flush ? (
        <div className={headed ? "border-t border-[var(--border-subtle)]" : ""}>{children}</div>
      ) : (
        <div className={`px-5 pb-5 ${headed ? "pt-3" : "pt-5"}`}>{children}</div>
      )}
    </section>
  );
}
