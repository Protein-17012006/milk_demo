"use client";

// The site's one window, built on the browser's <dialog>: Esc and a click outside close it, the page behind it cannot
// be reached, and the focus goes back to what opened it. A window opened from a window lies over it.

import React, { useId, useLayoutEffect, useRef } from "react";
import { X } from "lucide-react";
import { IconButton } from "./Button";

/** A click this soon after opening is the second half of a double click on what opened the window. */
const JUST_OPENED_MS = 400;

/** What turns a <dialog> into a window that is open as long as it is on the page. */
export function useModal(onClose: () => void) {
  const ref = useRef<HTMLDialogElement>(null);
  const openedAt = useRef(0);
  const pressedOutside = useRef(false); // a press that began inside, such as marking text, does not close the window
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (!dialog.open) dialog.showModal();
    openedAt.current = performance.now();
    return () => dialog.close(); // gives the focus back
  }, []);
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
      if (outside && performance.now() - openedAt.current > JUST_OPENED_MS) onClose();
    },
  };
}

const SIZES = { 480: "max-w-[480px]", 680: "max-w-[680px]", 820: "max-w-[820px]" };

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
  /** A name for checks: becomes data-dialog. */
  name?: string;
}

export function Dialog({ title, note, picture, size = 480, onClose, footer, children, name }: DialogProps) {
  const modal = useModal(onClose);
  const titleId = useId();
  return (
    <dialog
      {...modal}
      data-dialog={name}
      aria-labelledby={titleId}
      className={`m-auto max-h-none w-[calc(100%-32px)] ${SIZES[size]} overflow-visible bg-transparent p-0 backdrop:bg-black/40 dark:backdrop:bg-black/60`}
    >
      <div className="flex max-h-[calc(100dvh-32px)] flex-col overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--text-primary)] shadow-[0_12px_36px_rgba(0,0,0,0.18)] dark:shadow-[0_16px_48px_rgba(0,0,0,0.55)] md:max-h-[90dvh]">
        <div className="flex items-start gap-3 px-5 pb-3 pt-4">
          {picture}
          <div className="min-w-0 flex-1">
            <h2 id={titleId} className="text-title font-medium tracking-[-0.01em]">
              {title}
            </h2>
            {note && <div className="mt-0.5 text-body text-[var(--text-secondary)]">{note}</div>}
          </div>
          <IconButton label="Close" icon={X} onClick={onClose} className="-mr-2 -mt-1" />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pb-5">{children}</div>
        {footer && <div className="border-t border-[var(--border-subtle)] px-5 py-3">{footer}</div>}
      </div>
    </dialog>
  );
}
