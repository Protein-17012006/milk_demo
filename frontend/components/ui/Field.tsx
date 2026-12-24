// Boxes to type in and to choose from. On a phone their text is 16 px, so an iPhone does not zoom in when one is
// touched; the list of a choice is the browser's own.

import React, { useId } from "react";
import { ChevronDown } from "lucide-react";
import { FOCUS, type Icon } from "./Button";

const BOX =
  "rounded-[8px] border border-[var(--field)] bg-[var(--surface-elevated)] text-[var(--text-primary)] transition-colors hover:border-[var(--text-muted)]";
const TEXT = "text-body max-md:text-[16px]";

interface TextFieldProps extends React.ComponentPropsWithRef<"input"> {
  label: string;
  /** The label is only read aloud: the place says what the box is (a search box). */
  hideLabel?: boolean;
  /** Why the text cannot be used; shown under the box. */
  problem?: string | null;
  icon?: Icon;
  /** Inside the box at its right: a cross, an eye. */
  end?: React.ReactNode;
}

export function TextField({ label, hideLabel = false, problem, icon: Shape, end, className = "", ...input }: TextFieldProps) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={input.id ?? id} className={hideLabel ? "sr-only" : "mb-1 block text-note font-medium text-[var(--text-secondary)]"}>
        {label}
      </label>
      <div className={`flex h-9 items-center gap-2 px-3 has-[input:focus-visible]:outline-2 has-[input:focus-visible]:outline-offset-4 has-[input:focus-visible]:outline-[var(--focus)] max-md:h-11 ${BOX}`}>
        {Shape && <Shape className="h-4 w-4 shrink-0 text-[var(--text-muted)]" strokeWidth={1.8} />}
        <input
          id={id}
          aria-invalid={problem ? true : undefined}
          className={`min-w-0 flex-1 bg-transparent outline-none placeholder:text-[var(--text-muted)] disabled:opacity-60 ${TEXT}`}
          {...input}
        />
        {end}
      </div>
      {problem && (
        <p role="alert" className="mt-1 text-note text-[var(--danger-text)]">
          {problem}
        </p>
      )}
    </div>
  );
}

export interface SelectOption {
  value: string;
  label: string;
}

interface SelectProps extends Omit<React.ComponentPropsWithRef<"select">, "onChange" | "size"> {
  label: string;
  /** Height in pixels on a computer, as of a button beside it; on a phone both are 44. */
  size?: 36 | 32;
  /** Shown above the box; otherwise it is only read aloud, because the choice says what it is ("Last 14 days"). */
  showLabel?: boolean;
  options: SelectOption[];
  value: string;
  onChange: (value: string) => void;
}

export function Select({ label, showLabel = false, size = 36, options, value, onChange, className = "", ...rest }: SelectProps) {
  const id = useId();
  return (
    <div className={`min-w-0 ${className}`}>
      <label htmlFor={id} className={showLabel ? "mb-1 block text-note font-medium text-[var(--text-secondary)]" : "sr-only"}>
        {label}
      </label>
      <div className="relative">
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={`${size === 32 ? "h-8" : "h-9"} w-full cursor-pointer appearance-none truncate pl-3 pr-8 font-medium max-md:h-11 ${BOX} ${TEXT} ${FOCUS}`}
          {...rest}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value} className="bg-[var(--surface-elevated)] text-[var(--text-primary)]">
              {o.label}
            </option>
          ))}
        </select>
        <ChevronDown
          aria-hidden="true"
          className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
          strokeWidth={1.8}
        />
      </div>
    </div>
  );
}
