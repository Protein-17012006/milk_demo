"use client";

// The site's one window, built on the browser's <dialog>: Esc, a click outside and the browser's Back close it, the page
// behind it cannot be reached, and the focus goes back to what opened it. A window opened from a window lies over it.

import React, { useEffect, useId, useLayoutEffect, useRef } from "react";
import { X } from "lucide-react";
import { useJustShown } from "@/lib/use-just-shown";
import { takePlace } from "@/lib/window-places";
import { IconButton } from "./Button";

/** What turns a <dialog> into a window that is open as long as it is on the page. addressed: an address opened it
 * (?product=), so Back closes it already. */
export function useModal(onClose: () => void, addressed = false, about?: string) {
  const ref = useRef<HTMLDialogElement>(null);
  // a window that has just turned to something else (about) is as good as new: a second click of a double click is meant for what stood there
  const justOpened = useJustShown(about);
  const pressedOutside = useRef(false); // a press that began inside, such as marking text, does not close the window
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (!dialog.open) dialog.showModal();
    return () => dialog.close(); // gives the focus back
  }, []);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => (addressed ? undefined : takePlace(() => close.current())), [addressed]);
  return {
    ref,
    // Esc asks first; the page decides by taking the window away
    onCancel: (e: React.SyntheticEvent) => {
      if (e.target !== ref.current) return;
      e.preventDefault();
      onClose();
    },
    // a browser may close it without asking (Esc twice)
    onClose: () => {
      if (!ref.current?.open) onClose();
    },
    onMouseDown: (e: React.MouseEvent) => {
      pressedOutside.current = e.target === ref.current;
    },
    onClick: (e: React.MouseEvent) => {
      const outside = e.target === ref.current && pressedOutside.current;
      if (outside && !justOpened()) onClose();
    },
  };
}

/** The button that was pressed is gone, or waits: the keyboard goes on from the window's title, not from the page's top. */
export function focusTitle(dialog: Element | null | undefined) {
  if (document.activeElement === document.body) dialog?.querySelector<HTMLElement>("h2[tabindex]")?.focus({ preventScroll: true });
}

const SIZES = { 480: "max-w-[480px]", 680: "max-w-[680px]", 820: "max-w-[820px]", 1040: "max-w-[1040px]" };

interface DialogProps {
  title: React.ReactNode;
  /** Small words under the title. */
  note?: React.ReactNode;
  /** Before the title: a product's picture. */
  picture?: React.ReactNode;
  size?: keyof typeof SIZES;
  onClose: () => void;
  /** Buttons that stay in sight under the content. */
  footer?: React.ReactNode;
  children: React.ReactNode;
  /** The content ends in a bar of its own that stays in sight (`sticky bottom-0`), so no room is left under it. */
  bar?: boolean;
  /** Keeps its upper edge whatever it holds, so buttons that turn its pages stay under the pointer. */
  steady?: boolean;
  /** Classes for a height of its own, whatever it holds: the window and its foot then stay where they are. */
  height?: string;
  /** An address opened it (?product=), so the browser's Back closes it already. */
  addressed?: boolean;
  /** A name for checks: becomes data-dialog. */
  name?: string;
  /** Other marks for checks, set on the window itself, so that its title stands inside them too. */
  marks?: Record<`data-${string}`, boolean>;
  /** Said aloud when it changes: "Saved. 153 left." It is not drawn here. */
  said?: string;
  /** Keys pressed anywhere in the window. */
  onKeyDown?: (e: React.KeyboardEvent) => void;
  /** What the window is about. When it changes (the next alert), the title takes the focus and is read aloud. */
  about?: string;
}

export function Dialog({ title, note, picture, size = 480, onClose, footer, bar = false, steady = false, height = "", addressed, children, name, said = "", onKeyDown, about, marks }: DialogProps) {
  const modal = useModal(onClose, addressed, about);
  const titleId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const content = useRef<HTMLDivElement>(null);
  // the title has the focus when the window opens, and it stands outside of what scrolls
  const turn = (e: React.KeyboardEvent) => {
    const by = { PageDown: 0.9, PageUp: -0.9, ArrowDown: 0.12, ArrowUp: -0.12 }[e.key];
    if (!by || e.target !== heading.current) return;
    e.preventDefault();
    content.current?.scrollBy({ top: by * content.current.clientHeight });
  };
  useEffect(() => heading.current?.focus({ preventScroll: true }), [about]);
  // a title and buttons and nothing between them: no strip is left empty for a content that is not there
  const bare = children === null || children === undefined || children === false;
  return (
    <dialog
      {...modal}
      data-dialog={name}
      {...marks}
      onKeyDown={(e) => {
        turn(e);
        onKeyDown?.(e);
      }}
      aria-labelledby={titleId}
      className={`mx-auto max-h-none ${steady ? "mb-auto mt-[max(8px,calc(50dvh-300px))]" : "my-auto"} w-[calc(100%-32px)] max-sm:w-[calc(100%-16px)] ${SIZES[size]} overflow-visible bg-transparent p-0 backdrop:bg-black/40 dark:backdrop:bg-black/60`}
    >
      <div className={`flex flex-col overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--text-primary)] shadow-[0_12px_36px_rgba(0,0,0,0.18)] dark:shadow-[0_16px_48px_rgba(0,0,0,0.55)] ${steady ? "max-h-[min(600px,calc(100dvh-16px))]" : "max-h-[calc(100dvh-16px)] md:max-h-[92dvh]"} ${height}`}>
        <div className={`flex items-start gap-3 px-4 pt-4 sm:px-5 ${bare ? "pb-4" : "pb-1.5"}`}>
          {picture}
          <div className="min-w-0 flex-1">
            <h2 ref={heading} tabIndex={-1} id={titleId} className="text-title font-medium tracking-[-0.01em] outline-none">
              {title}
            </h2>
            {note && <div className="mt-0.5 text-body text-[var(--text-secondary)]">{note}</div>}
          </div>
          <IconButton label="Close" icon={X} onClick={onClose} className="-mr-2 -mt-1.5 max-md:-my-2.5" />
        </div>
        {!bare && <div ref={content} className={`min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pt-1.5 sm:px-5 ${bar ? "" : "pb-5"}`}>{children}</div>}
        <p role="status" className="sr-only">
          {said}
        </p>
        {footer && <div className="border-t border-[var(--border-subtle)] px-4 py-3 sm:px-5">{footer}</div>}
      </div>
    </dialog>
  );
}
