"use client";

import React, { useEffect, useRef, useState } from "react";

export type RevealVariant = "up" | "left" | "right" | "scale" | "fade";

interface ScrollRevealProps {
  children: React.ReactNode;
  variant?: RevealVariant;
  delayMs?: number;
  durationMs?: number;
  disabled?: boolean;
  className?: string;
  threshold?: number;
}

const HIDDEN_TRANSFORM: Record<RevealVariant, string> = {
  up: "translate3d(0, 34px, 0)",
  left: "translate3d(-32px, 0, 0)",
  right: "translate3d(32px, 0, 0)",
  scale: "translate3d(0, 22px, 0) scale(0.96)",
  fade: "translate3d(0, 0, 0)",
};

/**
 * Aura-style scroll-triggered reveal using IntersectionObserver.
 * Animates once on viewport entry and respects the global Reduced Motion toggle.
 */
export function ScrollReveal({
  children,
  variant = "up",
  delayMs = 0,
  durationMs = 750,
  disabled = false,
  className = "",
  threshold = 0.14,
}: ScrollRevealProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(false);

  useEffect(() => {
    if (disabled) return;
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setShown(true);
          observer.disconnect();
        }
      },
      { threshold, rootMargin: "0px 0px -40px 0px" }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [disabled, threshold]);

  const isVisible = disabled || shown;

  return (
    <div
      ref={ref}
      className={className}
      style={{
        opacity: isVisible ? 1 : 0,
        transform: isVisible ? "translate3d(0, 0, 0) scale(1)" : HIDDEN_TRANSFORM[variant],
        transition: disabled
          ? "none"
          : `opacity ${durationMs}ms cubic-bezier(0.22, 1, 0.36, 1) ${delayMs}ms, transform ${durationMs}ms cubic-bezier(0.22, 1, 0.36, 1) ${delayMs}ms`,
        willChange: isVisible ? "auto" : "opacity, transform",
      }}
    >
      {children}
    </div>
  );
}
