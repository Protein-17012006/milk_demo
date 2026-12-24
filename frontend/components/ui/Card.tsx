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

/** Gives a heading the keyboard where no button is left to take it: it becomes no tab stop and draws no ring. */
export function focusHeading(heading: HTMLElement) {
  heading.tabIndex = -1;
  heading.style.outline = "none";
  heading.focus({ preventScroll: true });
}

export function Card({ title, note, action, flush = false, className = "", children, ...rest }: CardProps) {
  const headed = Boolean(title || note || action);
  const bare = children === null || children === undefined || children === false;
  return (
    <section className={`rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] ${className}`} {...rest}>
      {headed && (
        // The note has the whole width, and an act that does not fit beside the title goes under it: on a phone a
        // column squeezed by the act breaks the words into a tower. The act's margin keeps the note close to the title.
        <div className={`flex flex-wrap items-center gap-x-4 px-5 pt-4 ${flush ? "pb-3" : ""}`}>
          {title && <h2 className="min-w-0 text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">{title}</h2>}
          {action && <div className="ml-auto shrink-0 md:-my-1.5">{action}</div>}
          {note && <div className="mt-0.5 basis-full text-body text-[var(--text-secondary)]">{note}</div>}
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
