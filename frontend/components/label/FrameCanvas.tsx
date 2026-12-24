"use client";

import React, { useEffect, useRef, useState } from "react";
import type { ApiStudioFrame } from "@/lib/api";
import type { Box } from "@/lib/frame-geometry";
import { markSize, pan, zoomAt, type View } from "@/lib/frame-view";
import type { FrameState, LegendEntry, Spot } from "@/lib/label-studio";
import type { Catalog } from "./ProductPicker";

const ORANGE = "#EE730A";
/** A press that moves less than this many screen pixels is a click, not a drag. */
const CLICK_SLOP = 4;
const ZOOM_STEP = 0.85;
const KEPT_MARK = "inline-block h-3 w-[18px] rounded-[2px] border-[1.5px] border-white/70";
const LEGEND: Record<LegendEntry, { mark: string; text: string }> = {
  kept: { mark: KEPT_MARK, text: "kept from earlier today" },
  machine: { mark: KEPT_MARK, text: "decided by the machine" },
  needs: { mark: "inline-block h-3 w-[18px] rounded-[2px] border-[2.5px] border-[#EE730A]", text: "needs you" },
  not_ours: { mark: "inline-block h-3 w-[18px] rounded-[2px] border-2 border-[#7C3AED]", text: "not our product" },
  cant_tell: { mark: "inline-block h-3 w-[18px] rounded-[2px] border-2 border-[#9CA3AF]", text: "can't tell" },
  missed: { mark: "inline-block h-3 w-3 rounded-full border-2 border-white bg-[#EE730A]", text: "missed unit" },
};

interface FrameCanvasProps {
  frame: ApiStudioFrame;
  fs: FrameState;
  size: { w: number; h: number };
  view: View;
  /** The day's default view: the zoom limit is taken from it. */
  base: View;
  hide: boolean;
  brightness: number;
  catalog: Catalog;
  legend: LegendEntry[];
  onView(view: View): void;
  /** Width / height of the drawing area, whenever it changes. */
  onAspect(aspect: number): void;
  onKeptClick(boxId: number): void;
  onSpotClick(index: number): void;
  onMarkClick(index: number): void;
  /** A click on the picture away from any box or mark, in frame pixels. */
  onPictureClick(x: number, y: number): void;
}

/** Where a spot is on the frame: its box, or for a unit with no box here now, its box on the earlier frame. */
export function spotBox(frame: ApiStudioFrame, spot: Spot | undefined): Box | null {
  if (!spot) return null;
  if (spot.kind === "lost") return spot.box;
  return frame.ai_boxes.find((b) => b.box_id === spot.boxId)?.box ?? null;
}

function toFrame(svg: SVGSVGElement, clientX: number, clientY: number): { x: number; y: number } | null {
  const ctm = svg.getScreenCTM();
  if (!ctm) return null;
  const p = new DOMPoint(clientX, clientY).matrixTransform(ctm.inverse());
  return { x: p.x, y: p.y };
}

/** What a spot's box is drawn in: orange until answered, then the answer's colour (one green for any product). */
function spotColor(spot: Spot, catalog: Catalog): string {
  if (spot.kind === "box") return spot.answer === null ? ORANGE : catalog.color(spot.answer);
  if (spot.result === "gone") return "#9CA3AF";
  if (spot.result === "still") return "#22C55E";
  if (spot.result === "other" && spot.answer !== null) return catalog.color(spot.answer);
  return ORANGE;
}

const answered = (spot: Spot) =>
  spot.kind === "box" ? spot.answer !== null : spot.result === "still" || spot.result === "gone" || spot.answer !== null;

/**
 * The frame as SVG: kept boxes thin and faint, the spot being asked heavy, orange and numbered, a spot still to ask thin
 * and pale, an answered one thin with a tick, marks as dots. The wheel zooms at the cursor, dragging pans, a click without
 * movement acts on what is under it.
 */
export function FrameCanvas(props: FrameCanvasProps) {
  const { frame, fs, size, view, base, hide, brightness, catalog, onView, onAspect } = props;
  const stageRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const press = useRef<{ x: number; y: number; view: View; moved: boolean; target: Element | null } | null>(null);
  const [dragging, setDragging] = useState(false);
  const [stage, setStage] = useState<{ w: number; h: number } | null>(null); // the drawing area, in screen pixels

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) {
        setStage({ w: width, h: height });
        onAspect(width / height);
      }
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [onAspect]);

  // React's own wheel listener is passive: the page would scroll instead of the picture zooming
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const p = toFrame(svg, e.clientX, e.clientY);
      if (p) onView(zoomAt(view, p.x, p.y, e.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP, base));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [view, base, onView]);

  const onPointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    press.current = { x: e.clientX, y: e.clientY, view, moved: false, target: e.target as Element };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const p = press.current;
    if (!p) return;
    const dx = e.clientX - p.x;
    const dy = e.clientY - p.y;
    if (!p.moved && Math.hypot(dx, dy) < CLICK_SLOP) return;
    if (!p.moved) setDragging(true);
    p.moved = true;
    const scale = e.currentTarget.getScreenCTM()?.a || 1; // screen pixels per frame pixel
    onView(pan(p.view, -dx / scale, -dy / scale));
  };
  const onPointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    const p = press.current;
    press.current = null;
    setDragging(false);
    if (!p || p.moved) return;
    const hit = (name: string) => p.target?.closest(`[data-${name}]`)?.getAttribute(`data-${name}`) ?? null;
    const kept = hit("kept");
    const spot = hit("spot");
    const mark = hit("mark");
    if (mark !== null) props.onMarkClick(Number(mark));
    else if (spot !== null) props.onSpotClick(Number(spot));
    else if (kept !== null) props.onKeptClick(Number(kept));
    else {
      const at = toFrame(e.currentTarget, e.clientX, e.clientY);
      if (at) props.onPictureClick(at.x, at.y);
    }
  };

  const font = markSize(view, stage);
  const filter = `brightness(${brightness / 100})`;
  const asked = new Set(fs.spots.flatMap((p) => (p.kind === "box" ? [p.boxId] : [])));
  const kept = frame.studio.boxes.filter((b) => b.state === "kept" && !asked.has(b.box_id));
  const boxOf = new Map(frame.ai_boxes.map((b) => [b.box_id, b.box]));
  const markName = (m: FrameState["marks"][number]) => (m.sku_id ? catalog.name(m.sku_id) : catalog.groupName(m.look_alikes));
  const cursor = dragging ? "cursor-grabbing" : fs.phase === "missed" ? "cursor-crosshair" : "cursor-grab";

  return (
    <div ref={stageRef} className="relative min-w-0 flex-1 bg-[#09090B]">
      <svg
        ref={svgRef}
        data-frame-canvas
        viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
        preserveAspectRatio="xMidYMid meet"
        className={`absolute inset-0 h-full w-full select-none ${cursor}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => {
          press.current = null;
          setDragging(false);
        }}
        role="img"
        aria-label={`Frame with ${frame.ai_boxes.length} boxes`}
      >
        <image href={frame.frame_url ?? ""} x={0} y={0} width={size.w} height={size.h} style={{ filter }} />
        {!hide &&
          kept.map((b) => {
            const box = boxOf.get(b.box_id);
            if (!box || b.state !== "kept") return null;
            const from = b.by === "machine" ? "decided by the machine" : `kept from ${b.from_time ?? "earlier today"}`;
            return (
              <rect
                key={`kept-${b.box_id}`}
                data-kept={b.box_id}
                x={box[0]}
                y={box[1]}
                width={box[2]}
                height={box[3]}
                fill="transparent"
                stroke={catalog.color(b.answer)}
                strokeOpacity={0.8}
                strokeWidth={1.4}
                vectorEffect="non-scaling-stroke"
                className="cursor-pointer"
              >
                <title>{`${catalog.name(b.answer)} · ${from} · click to answer it again`}</title>
              </rect>
            );
          })}
        {!hide &&
          fs.spots.map((spot, i) => {
            const box = spotBox(frame, spot);
            if (!box) return null;
            const [x, y, w, h] = box;
            const on = fs.phase === "spots" && i === fs.active;
            const done = answered(spot);
            const waiting = !done && !on; // still to be asked: it does not ask for the eye yet
            const color = spotColor(spot, catalog);
            const title = waiting ? `Spot ${i + 1}` : done && spot.answer !== null ? catalog.name(spot.answer) : null;
            return (
              <g key={`spot-${i}`} data-spot={i} className="cursor-pointer">
                {title !== null && <title>{title}</title>}
                {/* a clear fill still takes the click */}
                <rect x={x} y={y} width={w} height={h} fill={on ? color : "transparent"} fillOpacity={on ? 0.06 : undefined}
                  stroke={color} strokeOpacity={waiting ? 0.6 : undefined} strokeWidth={on ? 4 : waiting ? 1.5 : 2}
                  strokeDasharray={spot.kind === "lost" ? "8 5" : undefined} vectorEffect="non-scaling-stroke" />
                {on && (
                  <rect x={x - font * 0.35} y={y - font * 0.35} width={w + font * 0.7} height={h + font * 0.7} fill="none"
                    stroke="#FFFFFF" strokeWidth={1.5} vectorEffect="non-scaling-stroke" pointerEvents="none" />
                )}
                {!waiting && (
                  <text x={x} y={Math.max(y - font * 0.45, view.y + font)} fontSize={font} fontWeight={700} fill={color}
                    stroke="#FFFFFF" strokeWidth={font / 5} paintOrder="stroke" pointerEvents="none">
                    {on ? `${i + 1}${done ? " ✓" : ""}` : "✓"}
                  </text>
                )}
              </g>
            );
          })}
        {fs.marks.map((m, i) => (
          <g key={`mark-${i}-${m.x}-${m.y}`} data-mark={i} className="cursor-pointer">
            <title>
              {`${markName(m)} · ${m.kept ? `missed mark kept from ${m.from_time ?? "earlier today"}` : "missed mark"} · click to remove`}
            </title>
            <circle cx={m.x} cy={m.y} r={font * 0.5} fill={m.kept ? "rgba(238,115,10,0.25)" : ORANGE} stroke="#FFFFFF"
              strokeWidth={2} vectorEffect="non-scaling-stroke" />
            {m.sku_id === null && (
              <text x={m.x} y={m.y} fontSize={font * 0.6} fontWeight={700} fill="#FFFFFF" textAnchor="middle"
                dominantBaseline="central" pointerEvents="none">
                ?
              </text>
            )}
          </g>
        ))}
        {fs.pending && (
          // white under the orange, as every other mark: the unit clicked may be orange itself
          <g data-pending pointerEvents="none" fill="none">
            <circle cx={fs.pending.x} cy={fs.pending.y} r={font * 0.75} stroke="#FFFFFF" strokeWidth={7}
              vectorEffect="non-scaling-stroke" />
            <circle cx={fs.pending.x} cy={fs.pending.y} r={font * 0.75} stroke={ORANGE} strokeWidth={3}
              strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
          </g>
        )}
      </svg>
      <div data-legend className="pointer-events-none absolute bottom-2.5 left-3 flex max-w-[calc(100%-24px)] flex-wrap gap-x-3.5 rounded-xl border border-white/10 bg-[#09090B]/85 empty:hidden px-3 py-1.5 text-note text-zinc-300 backdrop-blur-sm">
        {props.legend.map((entry) => (
          <span key={entry} className="inline-flex items-center gap-1.5">
            <em className={LEGEND[entry].mark} />
            {LEGEND[entry].text}
          </span>
        ))}
      </div>
    </div>
  );
}
