"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError, createApiClient, type ApiStudioDayFrame, type ApiStudioFrame } from "@/lib/api";
import type { Box } from "@/lib/frame-geometry";
import { dayView, freeSide, reveal, type View } from "@/lib/frame-view";
import { inertOthers } from "@/lib/inert-others";
import { dayLabel } from "@/lib/label-home";
import { takePlace } from "@/lib/window-places";
import { Button, FOCUS, IconButton } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { SkeletonFrameCanvas } from "@/components/ui/Skeleton";
import {
  afterConflict,
  afterSave,
  answerForKey,
  answerSpot,
  cancelMark,
  canSave,
  clearDraft,
  CLOSED_WITH_YOUR_WORK,
  conflictNote,
  draftHeldWork,
  FINISHED_MEANWHILE,
  finishedInDay,
  goToSpot,
  keepEarlier,
  loadDraft,
  ownDrafts,
  lookBackNote,
  moveSpot,
  nameMark,
  nextStep,
  openFrame,
  passedOver,
  placeMark,
  removeMark,
  reopenBox,
  resolveLost,
  saveDraft,
  spotsLeft,
  legendEntries,
  toSaveBody,
  undo,
  walkOn,
  type FrameState,
  type LostResult,
} from "@/lib/label-studio";
import { DayStrip } from "./DayStrip";
import { FrameCanvas, spotBox } from "./FrameCanvas";
import { KeysPanel } from "./KeysPanel";
import { LookBackLine } from "./LookBackLine";
import { catalogOf, Kbd } from "./ProductPicker";
import { SpotPanel } from "./SpotPanel";
import { StudioFooter } from "./StudioFooter";

// the four kinds of frame and what each is for, as the labelling overlay says them
const PURPOSE_TEXT: Record<string, string> = {
  compare: "Compares two model versions",
  review: "The model was not sure about this one",
  training: "For training the model",
  scoring: "Counts in the accuracy on Model",
};

const STUDIO = '[role="dialog"][aria-label="Label studio"]';
/** Set once the Keys panel has opened by itself on this computer. */
const KEYS_SEEN = "milk-label-keys-seen";

const dayKey = (f: ApiStudioFrame) => `${f.camera_id}|${f.capture_timestamp.slice(0, 10)}`;
const errText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The browser's storage, or a store that keeps nothing when it is blocked. */
function browserStore(): Storage | Pick<Storage, "getItem" | "setItem" | "removeItem"> {
  try {
    return window.localStorage;
  } catch {
    return { getItem: () => null, setItem: () => undefined, removeItem: () => undefined };
  }
}

/** The panel has opened by itself since the page loaded: enough where the browser cannot store that it has. */
let keysShownHere = false;

/** The first labelling on this computer. A browser that blocks storage counts as not the first: the panel could not be
 * remembered and would open again every time. */
function firstLabelling(): boolean {
  if (keysShownHere) return false;
  try {
    return window.localStorage.getItem(KEYS_SEEN) === null;
  } catch {
    return false;
  }
}

/** The keyboard goes back to the button that opened the studio. When that one is gone it goes to the first Start button
 * (the Label page), or to what the page marks with data-focus-back (the Model page, where the last relabelled frame
 * takes the Relabel button away). The page reads its list again as the studio closes, and its buttons wait until then. */
function giveFocusBack(opener: Element | null) {
  const until = Date.now() + 10_000;
  const attempt = () => {
    const at = document.activeElement;
    if (document.querySelector(STUDIO) || (at && at !== document.body)) return; // another studio, or the person moved on
    const to = opener !== document.body && opener?.isConnected ? opener : document.querySelector("[data-start], [data-focus-back]");
    if (to instanceof HTMLElement && !to.matches(":disabled")) to.focus();
    else if (Date.now() < until) window.setTimeout(attempt, 100);
  };
  window.setTimeout(attempt);
}

/** The drafts of one account in it. */
const storage = (owner: string) => ownDrafts(browserStore(), owner);

/** Fields where a key is typing, not a command. */
function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  if (!el || !el.tagName) return false;
  if (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
  return el.tagName === "INPUT" && !["checkbox", "radio", "button"].includes((el as HTMLInputElement).type);
}

/** The frames a save or a skip closed by themselves (none while keeping is off). */
const closedIds = (res: { closed?: unknown[] }) => (res.closed ?? []).filter((c): c is string => typeof c === "string");

/** The times of the frames `ids`, from a day strip of their day ("" when one is not listed). */
function closedTimes(ids: string[], day: readonly ApiStudioDayFrame[]): string[] {
  return ids.map((id) => day.find((d) => d.audit_id === id)?.time ?? "");
}

interface LabelStudioProps {
  /** The frames to label, in order. */
  auditIds: string[];
  /** finished: true after the last frame of the list, false when the person closed the studio (✕ or Esc). */
  onClose(finished: boolean): void;
  /** Called after a save or a skip, so the page can reload its numbers. */
  onChanged(): void;
  /** A team admin may vouch for a frame's answers (answer key). */
  isAdmin: boolean;
  /** The list is of finished frames opened to relabel them (the Model page's "Relabel"): it is walked as given.
   * Without it the list is a worklist job, whose walk passes over the frames a day strip reports finished. */
  relabel?: boolean;
}

/**
 * The label studio: one frame at a time, full window. The spots the server asks are answered one key each, then the
 * person looks for units the model missed and saves. A saved frame of the day, or one closed by itself, opens from the
 * day strip as a look back, and saving or leaving it comes back to the person's frame. Every rule is in
 * lib/label-studio.ts; this file loads frames, holds the state, reads the keys and saves (spec
 * 2026-12-02-label-studio-design, 5.3, 5.4 and 5.7).
 */
export function LabelStudio({ auditIds, onClose, onChanged, isAdmin, relabel = false }: LabelStudioProps) {
  const { getIdToken, user } = useAuth();
  const owner = user?.sub ?? "";
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [cursor, setCursor] = useState(0); // the place in auditIds
  const [currentId, setCurrentId] = useState<string | undefined>(auditIds[0]);
  const [work, setWork] = useState<{ id: string; frame: ApiStudioFrame; fs: FrameState } | null>(null);
  const [size, setSize] = useState<{ id: string; w: number; h: number } | null>(null);
  // boxes of every frame this session loaded, by camera and day: the default view is the same for a day's frames
  const [dayBoxes, setDayBoxes] = useState<Record<string, Record<string, Box[]>>>({});
  const [aspect, setAspect] = useState(16 / 9);
  const [moved, setMoved] = useState<{ key: string; view: View } | null>(null); // zoomed or panned by the person
  const [hide, setHide] = useState(false);
  const [brightness, setBrightness] = useState(100);
  // "auto": opened by itself at the first labelling on this computer, and shut by the first answer
  const [keys, setKeys] = useState<"auto" | "asked" | null>(() => (firstLabelling() ? "auto" : null));
  // the button that opened the studio: read while rendering, before the page behind is made inert
  const [opener] = useState(() => document.activeElement);
  const [skipping, setSkipping] = useState(false);
  const [asKey, setAsKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<{ id: string; text: string } | null>(null); // the frame or its picture
  // a frame saved and kept on screen because marking it as an answer key failed: it is never sent again; `where` is
  // where Enter goes then (the next frame, or from a look back the person's frame), with `note` to read there
  const [held, setHeld] = useState<{
    id: string;
    where: { to: "home" } | { to: "next"; next: string | null };
    closed: string[];
    note: { on: string; end: string } | null;
  } | null>(null);
  // the end of the list reached with a word to read first (a frame finished meanwhile): the studio stays open on it
  const [ended, setEnded] = useState<string | null>(null);
  const [closed, setClosed] = useState<string[]>([]); // frames the last save closed by themselves
  const [reloadTick, setReloadTick] = useState(0);
  // a look back: a finished frame of the day opened from the day strip is on screen; `id` is the frame the person was
  // on (its unsaved answers stay in its draft) and `waiting` whether it waited then
  const [back, setBack] = useState<{ id: string; waiting: boolean } | null>(null);
  const settled = useRef(new Set<string>()); // saved, skipped or closed in this session: the walk passes them over
  const open = useRef(false); // false once the studio is closed: a save still running then walks on no further
  const linkRetried = useRef<string | null>(null); // the frame whose picture link was already fetched again
  const keepAnswers = useRef(false); // the next load only brings a fresh picture link
  // the next load of this frame, which waited when the person last had it, checks that it still waits
  const recheck = useRef<{ id: string; why: "conflict" | "return" } | null>(null);
  // what follows when that frame turns out finished; set after every render (it walks on from the current place)
  const finishedRef = useRef<(id: string, f: ApiStudioFrame, why: "conflict" | "return") => void>(() => undefined);
  const keysRef = useRef<HTMLDivElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  // the studio takes the focus and everything else of the page goes inert: Tab cannot leave it, and no key reaches a
  // control behind it. On close the page is as it was and the focus goes back.
  useEffect(() => {
    open.current = true;
    const studio = dialogRef.current;
    const wake = inertOthers(document.body.children as HTMLCollectionOf<HTMLElement>, studio);
    studio?.focus();
    return () => {
      open.current = false;
      wake();
      giveFocusBack(opener);
    };
  }, [opener]);

  // the browser's Back closes the studio as its X does, and the page stays; answers of a frame not saved are in its draft
  const close = useRef<() => void>(() => undefined);
  useEffect(() => takePlace(() => close.current()), []);

  // A look back's frame opens with its stored answers and has no draft; the person's own frame comes back with its
  // draft (lib loadDraft keeps what still applies). A frame that waited and is finished now is not shown as waiting.
  const lookingBack = back !== null;
  useEffect(() => {
    if (!currentId) return;
    let cancelled = false;
    api
      .getStudioFrame(currentId)
      .then((f) => {
        if (cancelled) return;
        // a worklist job's walk passes over what this frame's day strip reports finished (lib passedOver)
        for (const id of passedOver(f, relabel)) settled.current.add(id);
        const check = recheck.current?.id === currentId ? recheck.current : null;
        recheck.current = null;
        const linkOnly = keepAnswers.current && !check;
        keepAnswers.current = false;
        if (check && afterConflict(true, f.status) === "finished") {
          finishedRef.current(currentId, f, check.why);
          return;
        }
        const fs = lookingBack ? openFrame(f) : (loadDraft(storage(owner), currentId, f) ?? openFrame(f));
        setWork((prev) => (linkOnly && prev?.id === currentId ? { ...prev, frame: f } : { id: currentId, frame: f, fs }));
        const key = dayKey(f);
        setDayBoxes((prev) => ({ ...prev, [key]: { ...prev[key], [currentId]: f.ai_boxes.map((b) => b.box) } }));
      })
      .catch((err) => {
        if (!cancelled) setLoadError({ id: currentId, text: errText(err) });
      });
    return () => {
      cancelled = true;
    };
  }, [api, currentId, reloadTick, lookingBack, relabel, owner]);

  // The picture's size comes from the picture; a link that fails (it expires after 15 minutes) is asked for again once.
  // Keyed on the loaded frame object, new after every load, so "Try again" reloads the picture even if its link is the same.
  const loaded = work?.frame ?? null;
  const workId = work?.id;
  useEffect(() => {
    const frameUrl = loaded?.frame_url;
    if (!frameUrl || !workId) return;
    let alive = true;
    const img = new window.Image();
    img.onload = () => {
      if (alive) setSize({ id: workId, w: img.naturalWidth, h: img.naturalHeight });
    };
    img.onerror = () => {
      if (!alive) return;
      if (linkRetried.current !== workId) {
        linkRetried.current = workId;
        keepAnswers.current = true;
        setReloadTick((t) => t + 1);
      } else {
        setLoadError({ id: workId, text: "its picture did not load." });
      }
    };
    img.src = frameUrl;
    return () => {
      alive = false;
      img.onload = null;
      img.onerror = null;
    };
  }, [loaded, workId]);

  const frame = work && work.id === currentId ? work.frame : null;
  const fs = frame && work ? work.fs : null;
  const frameSize = size && size.id === currentId ? size : null;
  const failed = loadError && loadError.id === currentId ? loadError.text : null;
  const heldHere = held && held.id === currentId ? held : null;
  const catalog = useMemo(() => (frame ? catalogOf(frame) : null), [frame]);
  const day = frame ? dayKey(frame) : "";
  const base = useMemo(() => {
    if (!frameSize) return null;
    return dayView(Object.values(dayBoxes[day] ?? {}).flat(), frameSize.w, frameSize.h, aspect);
  }, [dayBoxes, day, frameSize, aspect]);
  const viewKey = base ? `${currentId}|${base.x}|${base.y}|${base.w}|${base.h}` : "";
  const view = moved && moved.key === viewKey ? moved.view : base;

  // the panel that opens by itself waits for the picture: only then is it known which side the asked box leaves free
  const keysOpen = keys === "asked" || (keys === "auto" && view !== null);
  const autoOpen = keys === "auto" && keysOpen;
  useEffect(() => {
    if (!autoOpen) return;
    keysShownHere = true;
    try {
      window.localStorage.setItem(KEYS_SEEN, "1");
    } catch {
      // not stored: it opens again after the page is loaded again
    }
  }, [autoOpen]);

  // the Keys panel closes on a click anywhere else
  useEffect(() => {
    if (!keysOpen) return;
    const onDown = (e: PointerEvent) => {
      const target = e.target as Element;
      if (!keysRef.current?.contains(target) && !target.closest?.("[data-keys-button]")) setKeys(null);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [keysOpen]);

  /** Every change of the frame's state: kept in the draft (a look back has none), the active spot kept in sight. None
   * once it is saved. */
  const apply = (next: FrameState) => {
    if (!work || !frame || next === work.fs || heldHere) return;
    if (!back) saveDraft(storage(owner), work.id, next);
    setWork({ ...work, fs: next });
    setMessage(null);
    const spotChanged = next.active !== work.fs.active || work.fs.phase !== "spots";
    const box = next.phase === "spots" && spotChanged ? spotBox(frame, next.spots[next.active]) : null;
    if (box && view) {
      const seen = reveal(view, box);
      if (seen !== view) setMoved({ key: viewKey, view: seen });
    }
  };

  const shutOwnKeys = () => setKeys((k) => (k === "auto" ? null : k));

  /** A change that answers something: the Keys panel that opened by itself has been read by now. */
  const answer = (next: FrameState) => {
    apply(next);
    shutOwnKeys();
  };

  /** The keyboard stays in the studio when what was pressed goes away: a day mark, the way back, the skip box. */
  const keepFocus = () => dialogRef.current?.focus({ preventScroll: true });

  const closeSkip = () => {
    setSkipping(false);
    keepFocus();
  };

  /** Shows another frame: a frame of the walk, a look back, or the way back from one. */
  const show = (id: string | undefined) => {
    linkRetried.current = null;
    setSkipping(false);
    setAsKey(false);
    setMoved(null);
    setHeld(null);
    setLoadError(null);
    setMessage(null);
    setCurrentId(id);
    shutOwnKeys();
    keepFocus();
  };

  /** After a save or a skip: the frame the server names next, else the next of the list not settled in this session;
   * closes after the last (lib walkOn). A note about the frame just left is read on the next frame, or, with none left,
   * the studio stays open on it with Close. */
  const goOn = (next: string | null, note: { on: string; end: string } | null = null) => {
    if (!open.current) return; // closed by the person while the save ran: not "finished"
    const where = walkOn(auditIds, cursor, settled.current, next, note);
    if (where.to === "close") {
      onClose(true);
      return;
    }
    setBack(null);
    if (where.to === "stay") {
      show(undefined);
      setEnded(where.message);
      return;
    }
    if (where.at >= 0) setCursor(where.at);
    show(where.id);
    setMessage(where.message);
  };

  /** A finished frame of the day, from the day strip: shown as a look back (lib dayMarkOpens says which marks open). */
  const openDay = (id: string) => {
    if (!work || !frame || busy || heldHere || id === currentId) return;
    setBack(back ?? { id: work.id, waiting: frame.status === "pending" });
    show(id);
  };

  /** Back from a look back to the frame the person was on, read again: what it asks may have changed meanwhile. */
  const toHome = (home: { id: string; waiting: boolean }) => {
    if (home.waiting) recheck.current = { id: home.id, why: "return" };
    setBack(null);
    show(home.id);
  };
  // a look back whose save closed the person's frame, kept on screen: the one way on is the footer's (Next frame)
  const heldOn = !!heldHere && heldHere.where.to === "next" && back !== null;
  const goBack = () => {
    if (back && !busy && !heldOn) toHome(back);
  };

  /** A frame that waited is finished now (lib afterConflict): its draft goes, the frames its day reports finished are
   * passed over, and the walk goes on as after a save, with a word on what happened. */
  const onFinished = (id: string, f: ApiStudioFrame, why: "conflict" | "return") => {
    clearDraft(storage(owner), id);
    for (const done of [id, ...finishedInDay(f.studio.day)]) settled.current.add(done);
    goOn(null, FINISHED_MEANWHILE[why]);
  };

  /** "Try again" on a frame that did not load: the frame again, or only a fresh picture link when it is open. */
  const retry = () => {
    setLoadError(null);
    keepAnswers.current = work?.id === currentId;
    setReloadTick((t) => t + 1);
  };

  const save = async () => {
    if (!work || !frame || !fs || !canSave(fs) || busy || heldHere) return;
    const body = toSaveBody(fs, frame.studio.version ?? null);
    const lookBack = back; // the frame a look back returns to, as it was when the save began
    setBusy(true);
    try {
      const res = await api.saveStudioFrame(work.id, body);
      if (!lookBack) clearDraft(storage(owner), work.id);
      const shut = closedIds(res);
      for (const id of [work.id, ...shut, ...(res.saved ? passedOver(res.saved, relabel) : [])]) settled.current.add(id);
      onChanged();
      // after a look back: back to the person's frame, unless the save closed it (then on to the next of the list); the
      // server's next only after saving a frame that was waiting when it was opened (lib afterSave)
      const where = afterSave({ waiting: frame.status === "pending" }, lookBack, shut, res.next ?? null);
      let note: { on: string; end: string } | null = null;
      if (lookBack && where.to === "next") {
        // the person's own frame closed by itself: what they had answered there is not stored, and they are told so
        if (draftHeldWork(storage(owner), lookBack.id)) note = CLOSED_WITH_YOUR_WORK;
        clearDraft(storage(owner), lookBack.id);
      }
      const times = closedTimes(shut, res.saved?.studio?.day ?? []);
      if (isAdmin && asKey) {
        try {
          await api.setAnswerKey(work.id, true);
        } catch (err) {
          // the answers are saved; the frame stays on screen so the reason can be read, and is not saved again
          setAsKey(false);
          setHeld({ id: work.id, where, closed: times, note });
          setMessage(`Saved, but not marked as an answer key: ${errText(err)}`);
          return;
        }
      }
      setClosed(times);
      if (lookBack && where.to === "home") toHome(lookBack);
      else goOn(where.to === "next" ? where.next : null, note);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // what the frame asks changed meanwhile (an earlier frame of the day was saved), the frame was finished, or a
        // finished frame's answers changed while it was open (FRAME_CHANGED): it is read again; while it waits, with
        // the answers that still apply (lib loadDraft), a finished one with its answers as they are now (its draft
        // goes), else the walk goes on (lib conflictNote says which)
        setMessage(conflictNote(err.code, !!lookBack));
        if (err.code === "FRAME_CHANGED" && !lookBack) clearDraft(storage(owner), work.id);
        if (!lookBack && frame.status === "pending") recheck.current = { id: work.id, why: "conflict" };
        keepAnswers.current = false;
        setReloadTick((t) => t + 1);
      } else {
        setMessage(`Not saved: ${errText(err)}`);
      }
    } finally {
      setBusy(false);
    }
  };

  /** Skips the frame: as after a save, the frames the skip let close are passed over and noted, and the walk goes to
   * the frame the server names next (lib afterSave). */
  const skip = async (reason: string, note: string) => {
    if (!work || !frame || busy || heldHere || back) return;
    setBusy(true);
    try {
      const res = await api.skipAudit(work.id, reason, note);
      clearDraft(storage(owner), work.id);
      const shut = closedIds(res);
      for (const id of [work.id, ...shut]) settled.current.add(id);
      onChanged();
      setClosed(closedTimes(shut, frame.studio.day));
      const where = afterSave({ waiting: frame.status === "pending" }, null, shut, res.next ?? null);
      goOn(where.to === "next" ? where.next : null);
    } catch (err) {
      setMessage(`Not skipped: ${errText(err)}`);
    } finally {
      setBusy(false);
    }
  };

  /** Enter and the big button: the missed step once every spot has its answer, then save; on a saved frame kept on
   * screen, on to the next frame (from a look back, back to the person's frame). */
  const go = () => {
    if (heldHere) {
      setClosed(heldHere.closed);
      if (heldHere.where.to === "home" && back) toHome(back);
      else goOn(heldHere.where.to === "next" ? heldHere.where.next : null, heldHere.note);
      return;
    }
    if (!fs) return;
    if (fs.phase === "spots") {
      const left = spotsLeft(fs);
      if (left > 0) setMessage(`${plural(left, "spot still needs", "spots still need")} an answer.`);
      else apply(nextStep(fs));
      return;
    }
    if (canSave(fs)) void save();
  };

  // K only after the box asked again was answered differently, and only while that answer still stands
  const check = fs?.check ?? null;
  const checkSpot = check ? fs?.spots.find((p) => p.kind === "box" && p.boxId === check.boxId) : undefined;
  const checkDiffers =
    check !== null && check.first !== null && check.same === false && checkSpot?.kind === "box" && checkSpot.answer !== check.earlier;
  const onKey = (e: KeyboardEvent) => {
    // a key in a field is typing; Esc also leaves from the Brightness slider and from the fields of the skip box
    const escapes =
      e.key === "Escape" &&
      ((e.target as HTMLInputElement).type === "range" || !!(e.target as Element).closest?.("[data-skip-box]"));
    if (isTyping(e.target) && !escapes) return;
    if (ended !== null && (e.key === "Enter" || (e.key === "Escape" && !keysOpen))) {
      e.preventDefault(); // the end of the list, kept open on a word to read: Enter and Esc close as its end does
      onClose(true);
      return;
    }
    if (e.key === "Escape") {
      // one thing at a time: the Keys panel, the skip box, a pending mark; with nothing open, back from a look back
      // (not while its save runs), else the studio closes
      if (keysOpen) setKeys(null);
      else if (skipping) closeSkip();
      else if (fs?.pending && !heldHere) apply(cancelMark(fs));
      else if (back && !heldOn) goBack();
      else onClose(false);
      return;
    }
    if (e.key === " ") {
      e.preventDefault(); // Space means nothing here: it neither scrolls nor presses a focused button
      return;
    }
    const plainKey = !e.ctrlKey && !e.metaKey && !e.altKey;
    // Enter on a focused mark of the day strip opens that frame, like a click (the button's own Enter)
    if (e.key === "Enter" && plainKey && (e.target as Element | null)?.closest?.("[data-day-open]")) return;
    if (e.key === "Enter" && plainKey) {
      e.preventDefault(); // a focused button must not also be pressed, also while a save runs or a frame loads
      if (frame && fs && !busy && !failed && !skipping) go();
      return;
    }
    if (!frame || !fs || busy || heldHere) return;
    const key = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && key === "z") {
      e.preventDefault();
      apply(undo(fs));
      return;
    }
    if (!plainKey || skipping) return;
    if (key === "z") apply(undo(fs));
    else if (key === "f") setMoved(null);
    else if (key === "h") setHide((h) => !h);
    else if (key === "k" && checkDiffers) apply(keepEarlier(fs, frame));
    else if (fs.phase === "missed") {
      if (e.key === "ArrowLeft" && !fs.pending && fs.spots.length > 0) apply(goToSpot(fs, fs.spots.length - 1));
    } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      apply(moveSpot(fs, e.key === "ArrowRight" ? 1 : -1));
    } else if (!e.repeat) {
      const spot = fs.spots[fs.active];
      const value = spot ? answerForKey(e.key, spot, frame) : null;
      if (!spot || value === null) return;
      e.preventDefault();
      answer(spot.kind === "lost" ? resolveLost(fs, value as LostResult) : answerSpot(fs, value));
    }
  };
  const onKeyRef = useRef(onKey);
  useEffect(() => {
    onKeyRef.current = onKey;
    finishedRef.current = onFinished;
    close.current = () => onClose(ended !== null);
  });
  useEffect(() => {
    const listener = (e: KeyboardEvent) => onKeyRef.current(e);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  const kept = frame && fs ? keptCounts(frame, fs) : { you: 0, machine: 0 };
  // answers kept from earlier make the counts of the frame mean something (and K, and "no box here now")
  const hasKept = kept.you + kept.machine > 0;
  const goReady = heldHere ? true : fs ? (fs.phase === "spots" ? spotsLeft(fs) === 0 : canSave(fs)) && !busy : false;
  const closedText = closed.every(Boolean)
    ? `${closed.join(", ")} had nothing new and closed by ${closed.length === 1 ? "itself" : "themselves"}`
    : `${plural(closed.length, "frame", "frames")} had nothing new and closed by ${closed.length === 1 ? "itself" : "themselves"}`;

  return createPortal(
    <div
      ref={dialogRef}
      tabIndex={-1}
      role="dialog"
      aria-modal="true"
      aria-label="Label studio"
      className="fixed inset-0 z-[60] flex flex-col bg-[var(--shell-bg)] text-body text-[var(--text-primary)] outline-none"
    >
      <div
        data-top-bar
        className="relative flex items-center gap-4 border-b border-[var(--border-subtle)] bg-[var(--shell-bg)] px-4 py-2 text-[var(--text-primary)]"
      >
        <span className="shrink-0 text-body font-medium text-[var(--text-primary)] max-lg:hidden">Label studio</span>
        {frame && (
          <span className="shrink-0 text-body text-[var(--text-secondary)]">
            {frame.camera_id} · {dayLabel(frame.capture_timestamp)}
          </span>
        )}
        {frame && currentId && (
          <DayStrip
            day={frame.studio.day}
            currentId={currentId}
            homeId={back?.id ?? null}
            onOpen={busy || heldHere ? null : openDay}
          />
        )}
        <div className="ml-auto flex shrink-0 items-center gap-3 text-[var(--text-secondary)]">
          <label className="flex items-center gap-1.5 text-note">
            Brightness
            <input
              type="range"
              min={60}
              max={220}
              value={brightness}
              onChange={(e) => setBrightness(Number(e.target.value))}
              onPointerUp={(e) => e.currentTarget.blur()} // the keys work again at once
              aria-label="Brightness"
              className={`w-[90px] cursor-pointer accent-[var(--text-secondary)] ${FOCUS}`}
            />
          </label>
          <Button size={32} data-keys-button aria-expanded={keysOpen} onClick={() => setKeys(keysOpen ? null : "asked")}>
            Keys
          </Button>
          <IconButton label="Close the label studio" icon={X} onClick={() => onClose(ended !== null)} />
        </div>
        {keysOpen && (
          <KeysPanel
            ref={keysRef}
            keeping={!!frame && (frame.studio.keeping || hasKept || frame.studio.lost.length > 0)}
            sameDay={!!frame?.studio.keeping}
            beside={autoOpen && view ? freeSide(view, frame && fs?.phase === "spots" ? spotBox(frame, fs.spots[fs.active]) : null) : null}
          />
        )}
      </div>

      <div
        data-info-line
        className="flex min-h-9 flex-wrap items-center gap-2.5 border-b border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-4 py-1.5 text-body text-[var(--text-secondary)]"
      >
        {frame && fs && (
          <>
            <b className="font-semibold tabular-nums text-[var(--text-primary)]">
              {frame.capture_timestamp.slice(11, 16)}
            </b>
            <span>{PURPOSE_TEXT[frame.purpose] ?? PURPOSE_TEXT.scoring}</span>
            {!back && hasKept && (
              // a look back asks every box again: "kept" and "for you" would say the opposite of what happened
              <>
                {kept.you > 0 && (
                  <span
                    data-kept-pill
                    className="rounded-full bg-[var(--surface-pill)] px-2.5 py-0.5 text-note font-medium text-[var(--text-secondary)]"
                  >
                    {kept.you} kept from earlier today
                  </span>
                )}
                {kept.machine > 0 && (
                  <span className="rounded-full bg-[var(--surface-pill)] px-2.5 py-0.5 text-note font-medium text-[var(--text-secondary)]">
                    {kept.machine} decided by the machine
                  </span>
                )}
                <span
                  data-for-you-pill
                  className="rounded-full bg-[var(--cta-soft-bg)] px-2.5 py-0.5 text-note font-medium text-[var(--cta-soft-text)]"
                >
                  {fs.spots.length} for you
                </span>
              </>
            )}
            {closed.length > 0 && (
              <span
                data-closed-note
                className="rounded-full bg-[var(--success-bg)] px-2.5 py-0.5 text-note font-medium text-[var(--success-text)]"
              >
                {closedText}
              </span>
            )}
            <span className="flex-1" />
            {hasKept && <span className="tabular-nums text-[var(--text-secondary)]">{plural(frame.ai_boxes.length, "box", "boxes")}</span>}
          </>
        )}
      </div>

      {back && (
        <LookBackLine
          text={frame ? lookBackNote(frame.studio.day.find((d) => d.audit_id === currentId)?.status ?? frame.status) : ""}
          busy={busy}
          onBack={heldOn ? null : goBack}
        />
      )}

      {message && (
        <p
          data-studio-message
          className="border-b border-[var(--border-subtle)] bg-[var(--cta-soft-bg)] px-4 py-2 text-body text-[var(--cta-soft-text)]"
        >
          {message}
        </p>
      )}

      <main className="flex min-h-0 flex-1">
        {ended !== null ? (
          <div
            data-ended
            className="flex min-w-0 flex-1 flex-col items-center justify-center gap-4 bg-[#09090B] px-8 text-center text-zinc-200"
          >
            <p className="max-w-[640px] leading-relaxed">{ended}</p>
            <Button kind="main" data-close-ended onClick={() => onClose(true)}>
              Close
              <Kbd light>Enter</Kbd>
            </Button>
          </div>
        ) : failed ? (
          <div data-load-error className="flex min-w-0 flex-1 items-center justify-center p-6">
            <Notice
              tone="attention"
              action={
                <div className="flex gap-2">
                  <Button size={32} data-retry onClick={retry}>
                    Try again
                  </Button>
                  <Button size={32} data-next-frame onClick={() => (back ? goBack() : goOn(null))}>
                    {back ? "Back to your frame" : "Next frame"}
                  </Button>
                </div>
              }
            >
              Could not open this frame: {failed}
            </Notice>
          </div>
        ) : frame && fs && frameSize && base && view && catalog ? (
          <FrameCanvas
            frame={frame}
            fs={fs}
            size={frameSize}
            view={view}
            base={base}
            hide={hide}
            brightness={brightness}
            catalog={catalog}
            legend={legendEntries(frame.studio.boxes, fs, hide)}
            onView={(v) => setMoved({ key: viewKey, view: v })}
            onAspect={setAspect}
            onKeptClick={(boxId) => apply(reopenBox(fs, boxId, frame))}
            onSpotClick={(index) => apply(goToSpot(fs, index))}
            onMarkClick={(index) => apply(removeMark(fs, index))}
            onPictureClick={(x, y) => apply(placeMark(fs, Math.round(x), Math.round(y)))}
          />
        ) : (
          <div className="flex min-w-0 flex-1 items-center justify-center bg-[#09090B] text-zinc-400">
            {!currentId ? "No frame to label." : frame && !frame.frame_url ? "This frame has no picture." : <SkeletonFrameCanvas />}
          </div>
        )}
        <aside
          data-spot-panel
          className={`${ended !== null ? "hidden" : "flex"} w-[392px] flex-none flex-col border-l border-[var(--border-subtle)] bg-[var(--canvas-bg)] text-[var(--text-primary)]`}
        >
          {frame && fs && catalog && (
            <SpotPanel
              frame={frame}
              fs={fs}
              size={frameSize}
              brightness={brightness}
              catalog={catalog}
              saved={heldHere ? (heldHere.where.to === "home" ? "your frame" : "next frame") : null}
              onAnswer={(value) => answer(answerSpot(fs, value))}
              onLost={(result) => answer(resolveLost(fs, result))}
              onMark={(sku, lookAlikes) => answer(nameMark(fs, sku, lookAlikes))}
            />
          )}
          <StudioFooter
            step={heldHere ? (heldHere.where.to === "home" ? "saved-back" : "saved") : (fs?.phase ?? "spots")}
            ready={goReady}
            busy={busy}
            canSkip={!!frame && !heldHere}
            skipping={skipping}
            onSkipping={(on) => (on ? setSkipping(true) : closeSkip())}
            onGo={go}
            onSkip={(reason, note) => void skip(reason, note)}
            isAdmin={isAdmin}
            asKey={asKey}
            onAsKey={setAsKey}
            lookBack={!!back}
          />
        </aside>
      </main>
    </div>,
    document.body
  );
}

/** Kept boxes not opened again: given by a person earlier today, or decided by the machine (review frames). */
function keptCounts(frame: ApiStudioFrame, fs: FrameState): { you: number; machine: number } {
  const asked = new Set(fs.spots.flatMap((p) => (p.kind === "box" ? [p.boxId] : [])));
  const kept = frame.studio.boxes.filter((b) => b.state === "kept" && !asked.has(b.box_id));
  const machine = kept.filter((b) => b.state === "kept" && b.by === "machine").length;
  return { you: kept.length - machine, machine };
}
