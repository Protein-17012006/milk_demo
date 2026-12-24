// The site's buttons: main (orange, at most one a page), neutral (grey), quiet (words only) and words (underlined, inside a
// line or a heading), the same looks on a link, and a round button that is only an icon.

import React from "react";
import Link from "next/link";
import { Loader2 } from "lucide-react";

export type Icon = React.ComponentType<{ className?: string; strokeWidth?: number }>;

interface Look {
  kind?: "main" | "neutral" | "quiet" | "words";
  /** Height in pixels on a computer; on a phone both are 40, enough for a finger. Underlined words are as high as a line,
   * and 32 writes them small. */
  size?: 36 | 32;
  icon?: Icon;
  /** As wide as its place. */
  block?: boolean;
}

const KINDS = {
  main: "bg-[var(--cta-bg)] text-white hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)]",
  neutral:
    "border border-[var(--border-subtle)] bg-[var(--surface-pill)] text-[var(--text-primary)] hover:bg-[var(--surface-pill-hover)]",
  quiet: "text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]",
};
const SIZES = { 36: "h-9 px-4 max-md:h-10", 32: "h-8 px-3 max-md:h-10" };
/** The keyboard's outline, the same on everything that can be pressed. */
export const FOCUS = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--focus)]";
/** The same, drawn inside: for a row or a photo that touches the edge of its card. */
export const FOCUS_INSIDE = "focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-[var(--focus)]";

const WORDS =
  "cursor-pointer rounded-[3px] font-medium underline decoration-[var(--line)] underline-offset-4 transition-colors hover:text-[var(--text-primary)] hover:decoration-[var(--text-primary)] disabled:cursor-not-allowed disabled:opacity-50 max-md:min-h-10";

function look({ kind = "neutral", size = 36, block = false }: Look, className: string): string {
  if (kind === "words") return `${WORDS} ${size === 32 ? "text-note text-[var(--text-secondary)]" : "text-body text-[var(--text-primary)]"} ${FOCUS} ${className}`;
  return `${block ? "flex w-full" : "inline-flex"} shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-full text-body font-medium transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS} ${SIZES[size]} ${KINDS[kind]} ${className}`;
}

type ButtonProps = Look & { busy?: boolean } & React.ComponentPropsWithRef<"button">;

/** busy: the act is on its way; the button waits and turns a small wheel. */
export function Button({ kind, size, icon: Shape, block, busy = false, className = "", type = "button", disabled, children, ...rest }: ButtonProps) {
  return (
    <button type={type} disabled={disabled || busy} aria-busy={busy || undefined} className={look({ kind, size, block }, className)} {...rest}>
      {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : Shape ? <Shape className="h-4 w-4" strokeWidth={1.9} /> : null}
      {children}
    </button>
  );
}

type LinkButtonProps = Look & React.ComponentPropsWithRef<typeof Link>;

export function LinkButton({ kind, size, icon: Shape, block, className = "", children, ...rest }: LinkButtonProps) {
  return (
    <Link className={look({ kind, size, block }, className)} {...rest}>
      {Shape ? <Shape className="h-4 w-4" strokeWidth={1.9} /> : null}
      {children}
    </Link>
  );
}

type IconButtonProps = { label: string; icon: Icon } & Omit<React.ComponentPropsWithRef<"button">, "children">;

/** A round button with only an icon; its label is read aloud and shown on hover. */
export function IconButton({ label, icon: Shape, className = "", type = "button", ...rest }: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-pill)] hover:text-[var(--text-primary)] cursor-pointer max-md:h-10 max-md:w-10 ${FOCUS} ${className}`}
      {...rest}
    >
      <Shape className="h-4 w-4" strokeWidth={1.8} />
    </button>
  );
}
