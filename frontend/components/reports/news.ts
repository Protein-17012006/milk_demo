"use client";

// A new reading on the drawn shelf. A light passes once over each row whose product ran out, went low or came back, and
// leaves its outline there for a second; behind the light stands what was read, before it what stood there. Every other
// new number only comes up in 180 ms. Any touch, key or turn of the wheel ends it at once, and a tab that was out of
// sight has nothing to catch up on.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { readingNews } from "@/lib/reading-news";
import type { ShelfNowRow } from "@/lib/shelf-now";

const PASS_MS = 900;
const APART_MS = 90;
const STAY_MS = 1000;
const FADE_MS = 180;

const lessMovement = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Fades an element in when `value` changes; what is there when the page opens is simply there. lit: the light brings the
 * new value, nothing else has to. */
export function useFadeOnChange<T extends HTMLElement>(value: unknown, lit = false) {
  const ref = useRef<T>(null);
  const shown = useRef(value);
  useLayoutEffect(() => {
    if (Object.is(shown.current, value)) return;
    const first = shown.current === null || shown.current === undefined;
    shown.current = value;
    if (!first && !lit) ref.current?.animate([{ opacity: 0 }, { opacity: 1 }], FADE_MS);
  }, [value, lit]);
  return ref;
}

/** The rows as they stood before a new reading, by product, for as long as the light passes over them. */
export type Before = Map<string, ShelfNowRow>;

/**
 * readAt: the time of the reading the rows are of. The returned rows are drawn over the new ones in [data-was]; the new
 * ones are in [data-is], the light in [data-light], the outline that stays in [data-stay].
 */
export function useReadingNews(rows: ShelfNowRow[] | null, readAt: string | null, list: React.RefObject<HTMLElement | null>): Before | null {
  const [seen, setSeen] = useState({ rows, readAt });
  const [before, setBefore] = useState<Before | null>(null);
  // Since the last reading the tab was out of sight: the next one is not played, it is only there.
  const [away, setAway] = useState(false);
  useEffect(() => {
    const look = () => document.visibilityState === "hidden" && setAway(true);
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, []);
  if (rows !== seen.rows || readAt !== seen.readAt) {
    setSeen({ rows, readAt });
    if (rows && seen.rows && readAt && seen.readAt && readAt > seen.readAt) {
      setAway(document.visibilityState === "hidden");
      const news = !away && document.visibilityState === "visible" && !lessMovement() ? readingNews(seen.rows, rows) : [];
      const was = new Map(seen.rows.map((r) => [r.skuId, r]));
      setBefore(news.length > 0 ? new Map(news.map((sku) => [sku, was.get(sku) as ShelfNowRow])) : null);
    }
  }

  useLayoutEffect(() => {
    if (!before) return;
    const running = [...(list.current?.querySelectorAll<HTMLElement>("[data-news]") ?? [])].flatMap((row, i) => pass(row, i * APART_MS));
    let ended = false;
    const end = () => {
      if (ended) return;
      ended = true;
      setBefore(null);
    };
    const last = running.at(-1);
    if (last) last.onfinish = end;
    else queueMicrotask(end);
    const hidden = () => document.visibilityState === "hidden" && end();
    const stops = ["pointerdown", "touchstart", "wheel", "keydown"] as const;
    for (const s of stops) window.addEventListener(s, end, { capture: true, passive: true });
    document.addEventListener("visibilitychange", hidden);
    return () => {
      ended = true;
      for (const s of stops) window.removeEventListener(s, end, { capture: true });
      document.removeEventListener("visibilitychange", hidden);
      for (const a of running) a.cancel();
    };
  }, [before, list]);

  return before;
}

/** One row: the light from its left end to its right, everything else timed by where the light is. */
function pass(row: HTMLElement, delay: number): Animation[] {
  const box = row.getBoundingClientRect();
  const timing: KeyframeAnimationOptions = { duration: PASS_MS, delay, fill: "both", easing: "cubic-bezier(0.45, 0, 0.55, 1)" };
  const all: Animation[] = [];
  for (const light of row.querySelectorAll<HTMLElement>("[data-light]")) {
    all.push(light.animate([{ opacity: 1, transform: "translateX(0)" }, { opacity: 1, transform: `translateX(${box.width}px)` }], { ...timing, fill: "forwards" }));
    all.push(light.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 90, delay: delay + PASS_MS, fill: "forwards" }));
  }
  for (const part of row.querySelectorAll<HTMLElement>("[data-was], [data-is]")) {
    const at = part.getBoundingClientRect();
    const share = (x: number) => Math.min(1, Math.max(0, (x - box.left) / box.width));
    if (part.closest("[data-words]")) {
      // words change as a whole when the light is at their middle: half of two words reads as a third
      const [a, b, mid] = [part.dataset.was === undefined ? 0 : 1, part.dataset.was === undefined ? 1 : 0, share((at.left + at.right) / 2)];
      all.push(part.animate([{ opacity: a, offset: 0 }, { opacity: a, offset: mid }, { opacity: b, offset: mid }, { opacity: b, offset: 1 }], timing));
      continue;
    }
    const [from, to] = part.dataset.was === undefined ? ["inset(-8px 100% -8px 0)", "inset(-8px 0 -8px 0)"] : ["inset(-8px 0 -8px 0)", "inset(-8px 0 -8px 100%)"];
    all.push(part.animate([{ clipPath: from, offset: 0 }, { clipPath: from, offset: share(at.left) }, { clipPath: to, offset: share(at.right) }, { clipPath: to, offset: 1 }], timing));
  }
  const stay = row.querySelector<HTMLElement>("[data-stay]");
  if (stay) {
    const whole = STAY_MS + FADE_MS;
    all.push(stay.animate([{ opacity: 1 }, { opacity: 1, offset: STAY_MS / whole }, { opacity: 0 }], { duration: whole, delay: delay + PASS_MS, fill: "forwards" }));
  }
  return all;
}

/** A place that stays under the hand that pressed there, when what stands above it becomes longer or shorter: call hold()
 * just before the change. what: moves with that change. */
export function useSteadyPlace<T extends HTMLElement>(what: unknown) {
  const place = useRef<T>(null);
  const held = useRef<number | null>(null);
  useLayoutEffect(() => {
    const pane = place.current?.closest("main");
    if (pane && place.current && held.current !== null) pane.scrollTop += place.current.getBoundingClientRect().top - held.current;
    held.current = null;
  }, [what]);
  const hold = useCallback(() => {
    held.current = place.current?.getBoundingClientRect().top ?? null;
  }, []);
  return [place, hold] as const;
}
