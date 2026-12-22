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
  const bare = children === null || children === undefined || children === false;
  return (
    <section className={`rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] ${className}`} {...rest}>
      {headed && (
        // On a phone the note takes the whole width under the title and the act: beside the act it breaks into a tower.
        <div className={`grid grid-cols-[minmax(0,1fr)_auto] content-start items-start gap-x-4 px-5 pt-4 ${flush ? "pb-3" : ""}`}>
          {title && <h2 className="col-start-1 text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{title}</h2>}
          {note && <div className="col-span-2 col-start-1 mt-0.5 text-body text-[var(--text-secondary)] sm:col-span-1">{note}</div>}
          {action && <div className="col-start-2 row-start-1 sm:row-span-2">{action}</div>}
        </div>
      )}
      {bare ? (
        <div className="pb-4" />
      ) : flush ? (
        <div className={headed ? "border-t border-[var(--border-subtle)]" : ""}>{children}</div>
      ) : (
        <div className={`px-5 pb-5 ${headed ? "pt-3" : "pt-5"}`}>{children}</div>
      )}
    </section>
  );
}
