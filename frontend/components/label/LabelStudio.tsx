"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError, createApiClient, type ApiStudioFrame, type ApiStudioSaved } from "@/lib/api";
import type { Box } from "@/lib/frame-geometry";
import { dayView, reveal, type View } from "@/lib/frame-view";
import {
  answerForKey,
  answerSpot,
  cancelMark,
  canSave,
  clearDraft,
  goToSpot,
  keepEarlier,
  loadDraft,
  moveSpot,
  nameMark,
  nextStep,
  openFrame,
  placeMark,
  removeMark,
  reopenBox,
  resolveLost,
  saveDraft,
  spotsLeft,
  toSaveBody,
  undo,
  type FrameState,
  type LostResult,
} from "@/lib/label-studio";
import { DayStrip } from "./DayStrip";
import { FrameCanvas, spotBox } from "./FrameCanvas";
import { catalogOf, Kbd } from "./ProductPicker";
import { SpotPanel } from "./SpotPanel";

// the four kinds of frame and what each is for, as the labelling overlay says them
const PURPOSE_TEXT: Record<string, string> = {
  compare: "Comparison frame — a frame a candidate model version read differently; never scored",
  review: "Review frame — machine-unsure cans; your choice teaches the auto-labeller, never scored",
  training: "Training frame — teaches the flavour gallery, never scored",
  scoring: "Scoring frame — counts in the accuracy numbers",
};
const SKIP_REASONS: { value: string; label: string }[] = [
  { value: "blurry", label: "Blurry frame" },
  { value: "blocked", label: "Shelf blocked (person, object)" },
  { value: "camera_moved", label: "Camera moved" },
  { value: "display_away", label: "Display not in view" },
  { value: "other", label: "Other" },
];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-11-30…" → "Sat 30 Nov" (weekday by Sakamoto's method: no clock, no time zone). */
function dayLabel(timestamp: string): string {
  const [y, m, d] = timestamp.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return timestamp.slice(0, 10);
  const t = [0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4];
  const yy = m < 3 ? y - 1 : y;
  const weekday = (yy + Math.floor(yy / 4) - Math.floor(yy / 100) + Math.floor(yy / 400) + t[m - 1] + d) % 7;
  return `${WEEKDAYS[weekday]} ${d} ${MONTHS[m - 1]}`;
}

const dayKey = (f: ApiStudioFrame) => `${f.camera_id}|${f.capture_timestamp.slice(0, 10)}`;
const errText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The browser's storage, or a store that keeps nothing when it is blocked. */
function storage(): Storage | Pick<Storage, "getItem" | "setItem" | "removeItem"> {
  try {
    return window.localStorage;
  } catch {
    return { getItem: () => null, setItem: () => undefined, removeItem: () => undefined };
  }
}

/** Fields where a key is typing, not a command. */
function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  if (!el || !el.tagName) return false;
  if (el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true;
  return el.tagName === "INPUT" && !["checkbox", "radio", "button"].includes((el as HTMLInputElement).type);
}

/** The times of the frames a save closed by themselves, from the saved frame's day ("" when one is not listed). */
function closedTimes(res: ApiStudioSaved): string[] {
  const day = res.saved?.studio?.day ?? [];
  return (res.closed ?? [])
    .filter((c): c is string => typeof c === "string")
    .map((id) => day.find((d) => d.audit_id === id)?.time ?? "");
}

interface LabelStudioProps {
  /** The frames to label, in order. */
  auditIds: string[];
  onClose(): void;
  /** Called after a save or a skip, so the page can reload its numbers. */
  onChanged(): void;
  /** A team admin may vouch for a frame's answers (answer key) and sees the technical line. */
  isAdmin: boolean;
}

/**
 * The label studio: one frame at a time, full window. The spots the server asks are answered one key each, then the
 * person looks for units the model missed and saves. Every rule is in lib/label-studio.ts; this file loads frames,
 * holds the state, reads the keys and saves (spec 2026-12-02-label-studio-design, 5.7).
 */
export function LabelStudio({ auditIds, onClose, onChanged, isAdmin }: LabelStudioProps) {
  const { getIdToken } = useAuth();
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
  const [keysOpen, setKeysOpen] = useState(false);
  const [skipping, setSkipping] = useState(false);
  const [skipReason, setSkipReason] = useState("blocked");
  const [skipNote, setSkipNote] = useState("");
  const [asKey, setAsKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [closed, setClosed] = useState<string[]>([]); // frames the last save closed by themselves
  const [tally, setTally] = useState({ answers: 0, boxes: 0, frames: 0 });
  const [reloadTick, setReloadTick] = useState(0);
  const linkRetried = useRef<string | null>(null); // the frame whose picture link was already fetched again
  const keepAnswers = useRef(false); // the next load only brings a fresh picture link
  const keysRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!currentId) return;
    let cancelled = false;
    api
      .getStudioFrame(currentId)
      .then((f) => {
        if (cancelled) return;
        const linkOnly = keepAnswers.current;
        keepAnswers.current = false;
        const fs = loadDraft(storage(), currentId, f) ?? openFrame(f);
        setWork((prev) => (linkOnly && prev?.id === currentId ? { ...prev, frame: f } : { id: currentId, frame: f, fs }));
        const key = dayKey(f);
        setDayBoxes((prev) => ({ ...prev, [key]: { ...prev[key], [currentId]: f.ai_boxes.map((b) => b.box) } }));
      })
      .catch((err) => {
        if (!cancelled) setMessage(`Could not open this frame: ${errText(err)}`);
      });
    return () => {
      cancelled = true;
    };
  }, [api, currentId, reloadTick]);

  // The picture's size comes from the picture; a link that fails (it expires after 15 minutes) is asked for again once.
  const frameUrl = work?.frame.frame_url ?? null;
  const workId = work?.id;
  useEffect(() => {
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
        setMessage("The frame could not be loaded. Close and open the frame again.");
      }
    };
    img.src = frameUrl;
    return () => {
      alive = false;
      img.onload = null;
      img.onerror = null;
    };
  }, [frameUrl, workId]);

  // the Keys panel closes on a click anywhere else
  useEffect(() => {
    if (!keysOpen) return;
    const onDown = (e: PointerEvent) => {
      const target = e.target as Element;
      if (!keysRef.current?.contains(target) && !target.closest?.("[data-keys-button]")) setKeysOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [keysOpen]);

  const frame = work && work.id === currentId ? work.frame : null;
  const fs = frame && work ? work.fs : null;
  const frameSize = size && size.id === currentId ? size : null;
  const catalog = useMemo(() => (frame ? catalogOf(frame) : null), [frame]);
  const day = frame ? dayKey(frame) : "";
  const base = useMemo(() => {
    if (!frameSize) return null;
    return dayView(Object.values(dayBoxes[day] ?? {}).flat(), frameSize.w, frameSize.h, aspect);
  }, [dayBoxes, day, frameSize, aspect]);
  const viewKey = base ? `${currentId}|${base.x}|${base.y}|${base.w}|${base.h}` : "";
  const view = moved && moved.key === viewKey ? moved.view : base;

  /** Every change of the frame's state: kept in the draft, the active spot kept in sight. */
  const apply = (next: FrameState) => {
    if (!work || !frame || next === work.fs) return;
    saveDraft(storage(), work.id, next);
    setWork({ ...work, fs: next });
    setMessage(null);
    const spotChanged = next.active !== work.fs.active || work.fs.phase !== "spots";
    const box = next.phase === "spots" && spotChanged ? spotBox(frame, next.spots[next.active]) : null;
    if (box && view) {
      const seen = reveal(view, box);
      if (seen !== view) setMoved({ key: viewKey, view: seen });
    }
  };

  /** After a save or a skip: the frame the server names next, else the next of the list; closes after the last. */
  const goOn = (next: string | null) => {
    const at = next ? auditIds.indexOf(next) : cursor + 1;
    const target = next ?? auditIds[at];
    if (!target) {
      onClose();
      return;
    }
    if (at >= 0) setCursor(at);
    linkRetried.current = null;
    setSkipping(false);
    setSkipNote("");
    setAsKey(false);
    setMoved(null);
    setCurrentId(target);
  };

  const save = async () => {
    if (!work || !frame || !fs || !canSave(fs) || busy) return;
    const body = toSaveBody(fs);
    setBusy(true);
    try {
      const res = await api.saveStudioFrame(work.id, body);
      clearDraft(storage(), work.id);
      setTally((t) => ({
        answers: t.answers + body.answers.length + body.lost.length + fs.marks.filter((m) => !m.kept).length,
        boxes: t.boxes + frame.ai_boxes.length,
        frames: t.frames + 1,
      }));
      onChanged();
      if (isAdmin && asKey) {
        try {
          await api.setAnswerKey(work.id, true);
        } catch (err) {
          // the answers are saved; the frame stays on screen so the reason can be read
          setAsKey(false);
          setMessage(`Saved, but not marked as an answer key: ${errText(err)}`);
          return;
        }
      }
      setClosed(closedTimes(res));
      goOn(res.next);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // an earlier frame of the day was saved meanwhile: the frame is opened again with the answers that still apply
        setMessage("Not saved: what this frame asks changed while you worked, so it was opened again.");
        setReloadTick((t) => t + 1);
      } else {
        setMessage(`Not saved: ${errText(err)}`);
      }
    } finally {
      setBusy(false);
    }
  };

  const skip = async () => {
    if (!work || busy) return;
    setBusy(true);
    try {
      await api.skipAudit(work.id, skipReason, skipNote);
      clearDraft(storage(), work.id);
      onChanged();
      setClosed([]);
      goOn(null);
    } catch (err) {
      setMessage(`Not skipped: ${errText(err)}`);
    } finally {
      setBusy(false);
    }
  };

  /** Enter and the big button: the missed step once every spot has its answer, then save. */
  const go = () => {
    if (!fs) return;
    if (fs.phase === "spots") {
      const left = spotsLeft(fs);
      if (left > 0) setMessage(`${plural(left, "spot still needs", "spots still need")} an answer.`);
      else apply(nextStep(fs));
      return;
    }
    if (canSave(fs)) void save();
  };

  // U only after the box asked again was answered differently, and only while that answer still stands
  const check = fs?.check ?? null;
  const checkSpot = check ? fs?.spots.find((p) => p.kind === "box" && p.boxId === check.boxId) : undefined;
  const checkDiffers =
    check !== null && check.first !== null && check.same === false && checkSpot?.kind === "box" && checkSpot.answer !== check.earlier;
  const onKey = (e: KeyboardEvent) => {
    if (isTyping(e.target)) return;
    if (e.key === "Escape") {
      setKeysOpen(false);
      setSkipping(false);
      if (fs?.pending) apply(cancelMark(fs));
      return;
    }
    if (!frame || !fs || busy) return;
    const key = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && key === "z") {
      e.preventDefault();
      apply(undo(fs));
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter") {
      e.preventDefault(); // a focused button must not also be pressed
      if (!skipping) go();
      return;
    }
    if (skipping) return;
    if (key === "z") apply(undo(fs));
    else if (key === "f") setMoved(null);
    else if (key === "h") setHide((h) => !h);
    else if (key === "u" && checkDiffers) apply(keepEarlier(fs, frame));
    else if (fs.phase === "missed") {
      if (e.key === "ArrowLeft" && !fs.pending && fs.spots.length > 0) apply(goToSpot(fs, fs.spots.length - 1));
    } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      apply(moveSpot(fs, e.key === "ArrowRight" ? 1 : -1));
    } else if (!e.repeat) {
      const spot = fs.spots[fs.active];
      const answer = spot ? answerForKey(e.key, spot, frame) : null;
      if (!spot || answer === null) return;
      e.preventDefault();
      apply(spot.kind === "lost" ? resolveLost(fs, answer as LostResult) : answerSpot(fs, answer));
    }
  };
  const onKeyRef = useRef(onKey);
  useEffect(() => {
    onKeyRef.current = onKey;
  });
  useEffect(() => {
    const listener = (e: KeyboardEvent) => onKeyRef.current(e);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  const kept = frame && fs ? keptCounts(frame, fs) : { you: 0, machine: 0 };
  const goReady = fs ? (fs.phase === "spots" ? spotsLeft(fs) === 0 : canSave(fs)) && !busy : false;
  const closedText = closed.every(Boolean)
    ? `${closed.join(", ")} had nothing new and closed by ${closed.length === 1 ? "itself" : "themselves"}`
    : `${plural(closed.length, "frame", "frames")} had nothing new and closed by ${closed.length === 1 ? "itself" : "themselves"}`;

  return createPortal(
    <div role="dialog" aria-modal="true" aria-label="Label studio" className="fixed inset-0 z-[60] flex flex-col bg-[#0B0F17] text-[13px] text-[#111827]">
      <div data-top-bar className="relative flex items-center gap-[18px] bg-[#111827] px-4 py-[9px] text-white">
        <span className="text-[14px] font-bold tracking-[0.2px]">Label studio</span>
        {frame && (
          <span className="shrink-0 text-[#C9CED6]">
            {frame.camera_id} · {dayLabel(frame.capture_timestamp)}
          </span>
        )}
        {frame && currentId && <DayStrip day={frame.studio.day} currentId={currentId} />}
        <div className="ml-auto flex items-center gap-3.5 text-[#C9CED6]">
          <label className="flex items-center gap-1.5 text-[12px]">
            Brightness
            <input
              type="range"
              min={60}
              max={220}
              value={brightness}
              onChange={(e) => setBrightness(Number(e.target.value))}
              onPointerUp={(e) => e.currentTarget.blur()} // the keys work again at once
              aria-label="Brightness"
              className="w-[90px]"
            />
          </label>
          <button
            type="button"
            data-keys-button
            onClick={() => setKeysOpen((o) => !o)}
            className="cursor-pointer rounded-[6px] border border-white/25 px-2.5 py-1 text-[12px] text-white hover:bg-white/10"
          >
            Keys
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close the label studio"
            className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-white hover:bg-white/10"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {keysOpen && <KeysPanel ref={keysRef} />}
      </div>

      <div data-info-line className="flex min-h-9 flex-wrap items-center gap-2.5 bg-[#1F2937] px-4 py-[7px] text-[#E5E7EB]">
        {frame && fs && (
          <>
            <b className="text-[14px] text-white">{frame.capture_timestamp.slice(11, 16)}</b>
            <span>{PURPOSE_TEXT[frame.purpose] ?? PURPOSE_TEXT.scoring}</span>
            <span className="rounded-full bg-white/10 px-[9px] py-0.5 text-[12px] font-semibold text-[#D1D5DB]">
              {kept.you} kept from earlier today
            </span>
            {kept.machine > 0 && (
              <span className="rounded-full bg-white/10 px-[9px] py-0.5 text-[12px] font-semibold text-[#D1D5DB]">
                {kept.machine} decided by the machine
              </span>
            )}
            <span className="rounded-full bg-[#EE730A] px-[9px] py-0.5 text-[12px] font-semibold text-white">
              {fs.spots.length} for you
            </span>
            {closed.length > 0 && (
              <span data-closed-note className="rounded-full bg-[#22C55E]/15 px-[9px] py-0.5 text-[12px] text-[#86EFAC]">
                {closedText}
              </span>
            )}
            <span className="flex-1" />
            {isAdmin && (
              <span data-technical className="text-[12px] text-white/70">
                <span className="font-mono">{frame.capture_id}</span> · {frame.capture_timestamp} · Model {frame.model_version}
              </span>
            )}
            <span>{plural(frame.ai_boxes.length, "box", "boxes")}</span>
          </>
        )}
      </div>

      {message && (
        <p data-studio-message className="bg-[#FFF7ED] px-4 py-2 text-[12.5px] text-[#7C2D12]">
          {message}
        </p>
      )}

      <main className="flex min-h-0 flex-1">
        {frame && fs && frameSize && base && view && catalog ? (
          <FrameCanvas
            frame={frame}
            fs={fs}
            size={frameSize}
            view={view}
            base={base}
            hide={hide}
            brightness={brightness}
            catalog={catalog}
            onView={(v) => setMoved({ key: viewKey, view: v })}
            onAspect={setAspect}
            onKeptClick={(boxId) => apply(reopenBox(fs, boxId))}
            onSpotClick={(index) => apply(goToSpot(fs, index))}
            onMarkClick={(index) => apply(removeMark(fs, index))}
            onPictureClick={(x, y) => apply(placeMark(fs, Math.round(x), Math.round(y)))}
          />
        ) : (
          <div className="flex min-w-0 flex-1 items-center justify-center text-[13px] text-white/70">
            {!currentId ? "No frame to label." : frame && !frame.frame_url ? "This frame has no picture." : "Loading…"}
          </div>
        )}
        <aside data-spot-panel className="flex w-[392px] flex-none flex-col border-l border-black bg-white">
          {frame && fs && catalog && (
            <SpotPanel
              frame={frame}
              fs={fs}
              size={frameSize}
              brightness={brightness}
              catalog={catalog}
              onAnswer={(answer) => apply(answerSpot(fs, answer))}
              onLost={(result) => apply(resolveLost(fs, result))}
              onMark={(sku, lookAlikes) => apply(nameMark(fs, sku, lookAlikes))}
            />
          )}
          <div data-footer className="mt-auto flex flex-col gap-2 border-t border-[#E5E7EB] px-3.5 pb-3 pt-2.5">
            {skipping ? (
              <div className="flex flex-col gap-2">
                <select aria-label="Skip reason" value={skipReason} onChange={(e) => setSkipReason(e.target.value)}
                  className="rounded-[6px] border border-black/15 px-2 py-1">
                  {SKIP_REASONS.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </select>
                <input aria-label="Skip note" value={skipNote} onChange={(e) => setSkipNote(e.target.value)}
                  placeholder="Note (optional)" className="rounded-[6px] border border-black/15 px-2 py-1" />
                <div className="flex gap-2">
                  <button type="button" disabled={busy} onClick={() => void skip()}
                    className="flex-1 cursor-pointer rounded-[8px] bg-[#111827] px-3 py-1.5 font-semibold text-white disabled:opacity-40">
                    Skip this frame
                  </button>
                  <button type="button" onClick={() => setSkipping(false)}
                    className="cursor-pointer rounded-[8px] px-3 py-1.5 text-[#6B7280] hover:bg-black/5">
                    Back
                  </button>
                </div>
              </div>
            ) : (
              <>
                <button
                  type="button"
                  data-go
                  disabled={!goReady}
                  onClick={go}
                  className="w-full cursor-pointer rounded-[9px] bg-[#EE730A] p-2.5 text-[14px] font-bold text-white disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {fs?.phase === "spots" ? "Next: anything missed?" : busy ? "Saving…" : "Save frame"}
                  <span className="ml-2">
                    <Kbd light>Enter</Kbd>
                  </span>
                </button>
                <div className="flex items-center gap-3">
                  <button type="button" data-skip disabled={!frame || busy} onClick={() => setSkipping(true)}
                    className="shrink-0 cursor-pointer rounded-[8px] border border-black/15 px-3 py-1 text-[12.5px] font-medium hover:bg-black/5 disabled:opacity-40">
                    Skip…
                  </button>
                  {isAdmin && (
                    <label className="flex min-w-0 items-start gap-2 text-[12.5px] leading-snug">
                      <input type="checkbox" data-answer-key checked={asKey} onChange={(e) => setAsKey(e.target.checked)}
                        className="mt-0.5 cursor-pointer" />
                      Use as answer key (I checked every unit)
                    </label>
                  )}
                </div>
              </>
            )}
            <p data-session-tally className="text-center text-[12px] text-[#6B7280]">
              Today: <b className="text-[#111827]">{tally.answers}</b> {tally.answers === 1 ? "answer" : "answers"} from you
              cover <b className="text-[#111827]">{tally.boxes}</b> {tally.boxes === 1 ? "box" : "boxes"} on{" "}
              <b className="text-[#111827]">{tally.frames}</b> {tally.frames === 1 ? "frame" : "frames"}.
            </p>
          </div>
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

function KeysPanel({ ref }: { ref: React.Ref<HTMLDivElement> }) {
  return (
    <div
      ref={ref}
      data-keys-panel
      className="absolute right-4 top-[46px] z-[70] w-[380px] rounded-[12px] bg-white px-4 py-3.5 leading-[1.9] text-[#111827] shadow-[0_12px_36px_rgba(0,0,0,0.45)]"
    >
      <h4 className="mb-1 font-semibold">Keys</h4>
      <Kbd>Q</Kbd> <Kbd>W</Kbd> <Kbd>E</Kbd> <Kbd>R</Kbd> <Kbd>T</Kbd> … say what the unit is (its look-alikes, in order)
      <br />
      <Kbd>1</Kbd> the model&apos;s name is right (when it shows one)
      <br />
      <Kbd>3</Kbd> not our product · <Kbd>4</Kbd> can&apos;t tell
      <br />
      no box here now: <Kbd>1</Kbd> still there · <Kbd>2</Kbd> gone · <Kbd>3</Kbd> something else
      <br />
      <Kbd>←</Kbd> <Kbd>→</Kbd> previous / next spot
      <br />
      <Kbd>Enter</Kbd> next step, then save the frame
      <br />
      <Kbd>Z</Kbd> or <Kbd>Ctrl</Kbd>+<Kbd>Z</Kbd> undo · <Kbd>U</Kbd> keep the earlier answer after a check
      <br />
      <Kbd>F</Kbd> fit the shelf · <Kbd>H</Kbd> hide boxes · <Kbd>Esc</Kbd> cancel a mark
    </div>
  );
}
