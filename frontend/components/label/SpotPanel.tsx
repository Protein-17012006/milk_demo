"use client";

import React from "react";
import type { ApiStudioFrame } from "@/lib/api";
import { closeUpRegion, type Box } from "@/lib/frame-geometry";
import { lostWasText, spotsLeft, type FrameState, type LostResult, type Reason, type Spot } from "@/lib/label-studio";
import { spotBox } from "./FrameCanvas";
import { Kbd, ProductPicker, type Catalog } from "./ProductPicker";

const PILLS: Partial<Record<Reason | "lost", { text: string; className: string }>> = {
  new: { text: "New here", className: "bg-[#FFEDD5] text-[#9A3412]" },
  diff: { text: "Looks different", className: "bg-[#FEF3C7] text-[#92400E]" },
  check: { text: "Check", className: "bg-[#DBEAFE] text-[#1E40AF]" },
  again: { text: "Answer again", className: "bg-[#EDE9FE] text-[#5B21B6]" },
  unsure: { text: "Machine unsure", className: "bg-[#F1F5F9] text-[#334155]" },
  lost: { text: "No box here now", className: "bg-[#FEE2E2] text-[#991B1B]" },
};

const LOST_CHOICES: { result: LostResult; key: string; text: string }[] = [
  { result: "still", key: "1", text: "Still there — the model missed it" },
  { result: "gone", key: "2", text: "Gone" },
  { result: "other", key: "3", text: "Something else is here" },
];

interface SpotPanelProps {
  frame: ApiStudioFrame;
  fs: FrameState;
  /** The frame's size, once its picture has loaded (the close-up needs it). */
  size: { w: number; h: number } | null;
  brightness: number;
  catalog: Catalog;
  /** The frame is saved and kept on screen (its answer-key mark failed): Enter goes on to the next frame, or from a
   * look back to the person's frame; it does not save. */
  saved?: "next frame" | "your frame" | null;
  onAnswer(answer: string): void;
  onLost(result: LostResult): void;
  onMark(sku: string | null, lookAlikes?: string[]): void;
}

const btn = "cursor-pointer rounded-[9px] border-[1.5px] bg-white text-left font-semibold";
const plain = (on: boolean) =>
  `${btn} flex items-center gap-2 px-[9px] py-[7px] text-[12.5px] ${
    on ? "border-[#6B7280] shadow-[inset_0_0_0_1.5px_#6B7280]" : "border-[#E5E7EB] hover:border-[#9CA3AF] hover:bg-[#FAFAFA]"
  }`;

function CloseUp({ url, size, box, brightness }: { url: string; size: { w: number; h: number }; box: Box; brightness: number }) {
  const r = closeUpRegion(box, size.w, size.h);
  return (
    <svg
      data-close-up
      viewBox={`${r.x} ${r.y} ${r.w} ${r.h}`}
      preserveAspectRatio="xMidYMid meet"
      className="block h-[230px] w-full shrink-0 rounded-[10px] bg-black"
      role="img"
      aria-label="Close-up of the spot"
    >
      <image href={url} x={0} y={0} width={size.w} height={size.h} style={{ filter: `brightness(${brightness / 100})` }} />
      <rect x={box[0]} y={box[1]} width={box[2]} height={box[3]} fill="none" stroke="#FFFFFF" strokeWidth={1.5}
        strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** One line under the spot's title saying why it is asked; never the name the model guessed. */
function reasonHint(frame: ApiStudioFrame, spot: Spot, catalog: Catalog): string {
  if (spot.kind === "lost") {
    const lost = frame.studio.lost.find((l) => l.lost_id === spot.lostId);
    return `a unit answered ${lost?.from_time ? `at ${lost.from_time}` : "earlier today"} has no box here now`;
  }
  if (spot.reason === "new") return "no unit stood here earlier today";
  if (spot.reason === "diff") return "a unit stood here earlier today, but it looks different now";
  if (spot.reason === "check") return "a kept answer is asked again now and then";
  if (spot.reason === "unsure") return "the machine could not tell which product this is";
  if (spot.reason === "again") {
    const entry = frame.studio.boxes.find((b) => b.box_id === spot.boxId);
    if (entry?.state !== "kept") return "";
    const from = entry.by === "machine" ? "decided by the machine" : entry.from_time ?? "earlier today";
    return `kept answer was ${catalog.name(entry.answer)} (${from})`;
  }
  return "";
}

/** What the person is told once they answered the box asked again: matched, kept the earlier, or changed. */
function checkNote(frame: ApiStudioFrame, fs: FrameState, catalog: Catalog): { ok: boolean; text: React.ReactNode } | null {
  const check = fs.check;
  if (!check || check.first === null || check.earlier === null) return null; // never before the person answered
  const spot = fs.spots.find((p) => p.kind === "box" && p.boxId === check.boxId);
  const now = spot?.kind === "box" ? spot.answer : null;
  if (now === null) return null;
  const entry = frame.studio.boxes.find((b) => b.box_id === check.boxId);
  const time = entry?.state === "ask" && entry.earlier?.from_time ? `at ${entry.earlier.from_time}` : "earlier today";
  if (check.same) return { ok: true, text: `Check: the same as the answer ${time}.` };
  if (now === check.earlier) return { ok: true, text: `Kept the earlier answer: ${catalog.name(now)}.` };
  const at = time.charAt(0).toUpperCase() + time.slice(1);
  return {
    ok: false,
    text: (
      <>
        {at} this was {catalog.name(check.earlier)}, now {catalog.name(now)}. Your new answer stands. Press <Kbd>K</Kbd>{" "}
        to keep the earlier one.
      </>
    ),
  };
}

function BoxSpot({ frame, fs, catalog, onAnswer }: Pick<SpotPanelProps, "frame" | "fs" | "catalog" | "onAnswer">) {
  const spot = fs.spots[fs.active];
  if (spot?.kind !== "box") return null;
  const box = frame.ai_boxes.find((b) => b.box_id === spot.boxId);
  const named = box?.sku_id ?? null; // only a name the server sent; a nameless box never gets one here
  const plainBox = box !== undefined && box.sku_id === null && !box.needs_flavour;
  return (
    <>
      <div className="text-[14px] font-bold">What is this unit?</div>
      {named !== null && (
        <button
          type="button"
          data-model-right
          onClick={() => onAnswer(named)}
          className={`${btn} flex w-full items-center gap-2.5 border-[#16A34A] px-3 py-[9px] text-[#166534] ${
            spot.answer === named ? "bg-[#DCFCE7] shadow-[inset_0_0_0_1.5px_#16A34A]" : "bg-[#F0FDF4] hover:bg-[#DCFCE7]"
          }`}
        >
          <Kbd>1</Kbd> The model says {catalog.name(named)}. That is right.
        </button>
      )}
      <ProductPicker
        key={`pick-${fs.active}`}
        catalog={catalog}
        group={box?.look_alikes ?? []}
        withKeys
        selected={spot.answer}
        onPick={onAnswer}
      />
      <div className="flex gap-[7px]">
        <button type="button" data-answer="not_ours" onClick={() => onAnswer("not_ours")} className={`${plain(spot.answer === "not_ours")} flex-1`}>
          <Kbd>3</Kbd> Not our product
        </button>
        <button type="button" data-answer="cant_tell" onClick={() => onAnswer("cant_tell")} className={`${plain(spot.answer === "cant_tell")} flex-1`}>
          <Kbd>4</Kbd> Can&apos;t tell
        </button>
      </div>
      {plainBox && (
        <button type="button" data-answer="not_goods" onClick={() => onAnswer("not_goods")} className={plain(spot.answer === "not_goods")}>
          Not a product at all
        </button>
      )}
    </>
  );
}

/** A unit that has no box here now: what it was answered as earlier (a person's answer: it names no model guess), and
 * the three ways to answer. */
function LostSpot({ frame, fs, catalog, onAnswer, onLost }: Pick<SpotPanelProps, "frame" | "fs" | "catalog" | "onAnswer" | "onLost">) {
  const spot = fs.spots[fs.active];
  if (spot?.kind !== "lost") return null;
  const lost = frame.studio.lost.find((l) => l.lost_id === spot.lostId);
  return (
    <>
      <div className="text-[14px] font-bold">Is the unit still there?</div>
      {lost && (
        <p data-lost-was className="text-[13px] text-[#374151]">
          {lostWasText(lost.from_time, catalog.name(lost.answer))}
        </p>
      )}
      {LOST_CHOICES.map((c) => (
        <button key={c.result} type="button" data-lost={c.result} onClick={() => onLost(c.result)} className={plain(spot.result === c.result)}>
          <Kbd>{c.key}</Kbd> {c.text}
        </button>
      ))}
      {spot.result === "other" && (
        <>
          <div className="text-[14px] font-bold">What is here now?</div>
          <ProductPicker key={`lost-${fs.active}`} catalog={catalog} group={[]} withKeys={false} selected={spot.answer}
            onPick={onAnswer} listOpen />
        </>
      )}
    </>
  );
}

function MissedStep({ frame, fs, catalog, saved, onMark }: Pick<SpotPanelProps, "frame" | "fs" | "catalog" | "saved" | "onMark">) {
  const groups = frame.missed_groups ?? [];
  const keptMarks = fs.marks.filter((m) => m.kept).length;
  const mine = fs.marks.length - keptMarks;
  const products = [...new Set(groups.flatMap((g) => g.look_alikes))];
  return (
    <>
      <div className="text-[14px] font-bold">Anything the model missed?</div>
      <p data-missed-guidance className="text-[13px] leading-normal text-[#374151]">
        Look over the shelf and click each unit that has no box. A unit that is partly covered (under a bag, behind a
        tub or a net) is still on the shelf: mark it too
        {groups.length > 0 ? "; when only its lid shows, pick its brand's “flavour not visible”" : ""}.{" "}
        {keptMarks > 0
          ? `${keptMarks} ${keptMarks === 1 ? "mark" : "marks"} from earlier today ${keptMarks === 1 ? "is" : "are"} already there (pale dots). `
          : ""}
        Click a dot to remove it.
      </p>
      {fs.pending ? (
        <>
          <div className="text-[14px] font-bold">What is the unit you clicked?</div>
          {groups.length > 0 && (
            <div className="flex flex-wrap gap-[7px]">
              {groups.map((g) => (
                <button key={g.name} type="button" data-group={g.name} onClick={() => onMark(null, g.look_alikes)}
                  className={plain(false)}>
                  <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#EE730A] text-[10px] font-bold text-white">?</span>
                  {g.name}
                </button>
              ))}
            </div>
          )}
          <ProductPicker catalog={catalog} group={products} withKeys={false} selected={null} onPick={(label) => onMark(label)} />
          <div className="text-[12px] text-[#6B7280]">
            <Kbd>Esc</Kbd> cancel this mark
          </div>
        </>
      ) : saved ? (
        <div data-saved-note className="rounded-[8px] bg-[#DCFCE7] px-2.5 py-[7px] text-[12.5px] leading-snug text-[#166534]">
          Saved. Press <Kbd>Enter</Kbd> {saved === "your frame" ? "to go back to your frame" : "for the next frame"}.
        </div>
      ) : (
        <div className="rounded-[8px] bg-[#E0F2FE] px-2.5 py-[7px] text-[12.5px] leading-snug text-[#075985]">
          {mine > 0 ? `${mine} new ${mine === 1 ? "mark" : "marks"} on this frame. ` : ""}Nothing more to add? Press{" "}
          <Kbd>Enter</Kbd> to save.
        </div>
      )}
    </>
  );
}

/** The kept answers of the frame by product, and how to change one. */
function KeptSummary({ frame, fs, catalog }: Pick<SpotPanelProps, "frame" | "fs" | "catalog">) {
  const asked = new Set(fs.spots.flatMap((p) => (p.kind === "box" ? [p.boxId] : [])));
  const counts = new Map<string, number>();
  for (const b of frame.studio.boxes) {
    if (b.state === "kept" && !asked.has(b.box_id)) counts.set(b.answer, (counts.get(b.answer) ?? 0) + 1);
  }
  if (counts.size === 0) return null;
  const total = [...counts.values()].reduce((a, n) => a + n, 0);
  const byMachine = frame.studio.boxes.every((b) => b.state !== "kept" || b.by === "machine");
  return (
    <div className="border-t border-[#E5E7EB] pt-[9px]">
      <h4 className="mb-1.5 text-[11.5px] font-semibold uppercase tracking-[0.5px] text-[#6B7280]">
        {byMachine ? "Decided by the machine" : "Kept from earlier today"} · {total}
      </h4>
      <div className="flex flex-wrap gap-[5px]">
        {[...counts.entries()]
          .sort((a, b) => b[1] - a[1])
          .map(([answer, n]) => (
            <span key={answer} className="inline-flex items-center gap-[5px] rounded-full bg-[#F3F4F6] px-2 py-0.5 text-[12px]">
              <i className="h-2 w-2 rounded-full" style={{ background: catalog.color(answer) }} />
              {catalog.name(answer)} × {n}
            </span>
          ))}
      </div>
      <p className="mt-1.5 text-[12px] leading-normal text-[#6B7280]">
        A kept answer is wrong? Click its faint box on the picture to answer it again.
      </p>
    </div>
  );
}

/** The right panel: the three steps, the active spot (or the missed step), and what was kept. */
export function SpotPanel(props: SpotPanelProps) {
  const { frame, fs, size, brightness, catalog } = props;
  const answered = fs.spots.length - spotsLeft(fs);
  const spot = fs.phase === "spots" ? fs.spots[fs.active] : undefined;
  const box = spotBox(frame, spot);
  const pill = spot ? PILLS[spot.kind === "lost" ? "lost" : spot.reason] : undefined;
  const hint = spot ? reasonHint(frame, spot, catalog) : "";
  const note = checkNote(frame, fs, catalog);
  const step = (on: boolean, ok: boolean) =>
    `flex-auto whitespace-nowrap rounded-[7px] px-2 py-[5px] text-[12px] font-semibold ${
      on ? "bg-[#111827] text-white" : ok ? "bg-[#DCFCE7] text-[#166534]" : "bg-[#F3F4F6] text-[#6B7280]"
    }`;

  return (
    <>
      <div data-steps className="flex gap-1.5 border-b border-[#E5E7EB] px-3.5 py-2.5">
        <div className={step(fs.phase === "spots", fs.phase !== "spots")}>
          1 · New spots {answered}/{fs.spots.length}
        </div>
        <div className={step(fs.phase === "missed", false)}>2 · Anything missed?</div>
        <div className={step(false, false)}>3 · Save</div>
      </div>
      <div data-spot-body className="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto px-3.5 py-3 [&>*]:shrink-0">
        {note && (
          <div
            data-check-note
            className={`rounded-[8px] px-2.5 py-[7px] text-[12.5px] leading-snug ${
              note.ok ? "bg-[#DCFCE7] text-[#166534]" : "bg-[#FEF3C7] text-[#92400E]"
            }`}
          >
            {note.text}
          </div>
        )}
        {spot ? (
          <>
            <div className="flex flex-wrap items-baseline gap-2">
              <span className="text-[14px] font-bold">
                Spot {fs.active + 1} of {fs.spots.length}
              </span>
              {pill && <span className={`rounded-full px-[9px] py-0.5 text-[12px] font-semibold ${pill.className}`}>{pill.text}</span>}
              {hint && <small className="text-[12px] text-[#6B7280]">{hint}</small>}
            </div>
            {box && size && frame.frame_url && <CloseUp url={frame.frame_url} size={size} box={box} brightness={brightness} />}
            <BoxSpot {...props} />
            <LostSpot {...props} />
            <div className="text-[12px] leading-normal text-[#6B7280]">
              <Kbd>←</Kbd> <Kbd>→</Kbd> move between spots · <Kbd>Z</Kbd> undo
              {spotsLeft(fs) === 0 ? (
                <>
                  {" "}
                  · <Kbd>Enter</Kbd> next step
                </>
              ) : null}
            </div>
          </>
        ) : (
          <MissedStep {...props} />
        )}
        <KeptSummary {...props} />
      </div>
    </>
  );
}
