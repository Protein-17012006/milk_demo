"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Maximize2, X, ZoomIn } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { createApiClient, type ApiAuditDetail } from "@/lib/api";
import { closeUpRegion, focusRegion, type Box } from "@/lib/frame-geometry";
import {
  canSave,
  FLAVOUR_KEYS,
  flavourForKey,
  markRestCorrect,
  nextUnjudged,
  nextVerdict,
  restCount,
  showsModelTotals,
  toPayload,
  totalsBySku,
  verdictForKey,
  withArrivals,
  type BoxLabel,
  type LabelBox,
  type MissedPoint,
  missedPointFor,
  type Verdict,
} from "@/lib/audit-labeling";

const VERDICT_STYLE: Record<string, { color: string; label: string }> = {
  none: { color: "#9CA3AF", label: "Not judged" },
  correct: { color: "#16A34A", label: "Right" },
  wrong_sku: { color: "#DC2626", label: "Wrong SKU" },
  not_product: { color: "#7C3AED", label: "Not our SKU" },
  out_of_scope: { color: "#6B7280", label: "Out of scope" },
  // a flavour picked for a box with no suggestion: an answer, not a mistake of the model's
  flavour: { color: "#2563EB", label: "Flavour" },
};

/** How a box's verdict is drawn: on a box without a suggestion, Wrong SKU is the flavour the person picked. */
const styleOf = (box: LabelBox, verdict: Verdict | null) =>
  box.needs_flavour && verdict === "wrong_sku" ? VERDICT_STYLE.flavour : VERDICT_STYLE[verdict ?? "none"];
const MISSED_COLOR = "#EE730A";
const SKIP_REASONS: { value: string; label: string }[] = [
  { value: "blurry", label: "Blurry frame" },
  { value: "blocked", label: "Shelf blocked (person, object)" },
  { value: "camera_moved", label: "Camera moved" },
  { value: "display_away", label: "Display not in view" },
  { value: "other", label: "Other" },
];

interface AuditLabelerProps {
  /** Audits to label, oldest first: pending ones, or done ones to relabel under the current rule (their saved verdicts load
   * first). Next moves along this list. */
  auditIds: string[];
  onClose(): void;
  /** Called after a save or a skip, so the page can reload its numbers. */
  onChanged(): void;
  /** A team admin may vouch for the frame they just labelled: its answers become an answer key. */
  isAdmin?: boolean;
  /** Labelling the pending queue (not relabelling old frames): frames that enter the queue meanwhile come next. */
  followQueue?: boolean;
}

/**
 * Labels one sampled frame at a time: click a box to cycle Right → Wrong SKU → Not our SKU → Out of scope, pick the right
 * SKU for wrong boxes, click empty shelf to add a unit the model missed. Spec 2026-11-23, section 7.
 * Faster ways to the same labels: keys 1 to 4 judge the highlighted box and move on, one button marks every box
 * left as right, and Enter saves once Save is allowed. The rule for saving is unchanged (canSave).
 */
export function AuditLabeler({
  auditIds,
  onClose,
  onChanged,
  isAdmin = false,
  followQueue = false,
}: AuditLabelerProps) {
  const { getIdToken } = useAuth();
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [index, setIndex] = useState(0);
  // the frames of this session; with followQueue, frames that entered the queue since it began are added
  const [queue, setQueue] = useState(auditIds);
  // team admins: mark this frame's answers as an answer key once they are saved
  const [asKey, setAsKey] = useState(false);
  const [detail, setDetail] = useState<ApiAuditDetail | null>(null);
  const [labels, setLabels] = useState<Record<number, BoxLabel>>({});
  const [missed, setMissed] = useState<MissedPoint[]>([]);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [zoomed, setZoomed] = useState(true);
  const [pendingPoint, setPendingPoint] = useState<{ x: number; y: number } | null>(null);
  const [skipping, setSkipping] = useState(false);
  const [skipReason, setSkipReason] = useState("blocked");
  const [skipNote, setSkipNote] = useState("");
  const [missesChecked, setMissesChecked] = useState(false);
  // the box the number keys judge; it starts at the first box without a verdict and follows clicks
  const [activeBox, setActiveBox] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0); // bumped to fetch a fresh signed link
  const reloadedRef = useRef(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const auditId = queue[index];

  useEffect(() => {
    if (!auditId) return;
    let cancelled = false;
    api
      .getAudit(auditId)
      .then((d) => {
        if (cancelled) return;
        const fromSaved: Record<number, BoxLabel> = {};
        for (const v of d.verdicts) fromSaved[v.box_id] = { verdict: v.verdict, trueSku: v.true_sku_id ?? null };
        setDetail(d);
        setLabels(fromSaved);
        setActiveBox(nextUnjudged(d.ai_boxes, fromSaved, null));
        setMissed(d.missed.map((m) => ({ ...m })));
        setMessage(null);
      })
      .catch((err) => {
        if (!cancelled) setMessage(`Could not open this frame: ${err instanceof Error ? err.message : String(err)}`);
      });
    return () => {
      cancelled = true;
    };
  }, [api, auditId, reloadTick]);

  // The frame's real size comes from the image itself; an expired link (15 min) is fetched again once.
  useEffect(() => {
    if (!detail?.frame_url) return;
    let alive = true;
    const img = new window.Image();
    img.onload = () => {
      if (alive) setSize({ w: img.naturalWidth, h: img.naturalHeight });
    };
    img.onerror = () => {
      if (!alive) return;
      if (!reloadedRef.current) {
        reloadedRef.current = true;
        setReloadTick((t) => t + 1);
      } else {
        setMessage("The frame could not be loaded. Close and open the frame again.");
      }
    };
    img.src = detail.frame_url;
    return () => {
      alive = false;
      img.onload = null;
      img.onerror = null;
    };
  }, [detail]);

  const names = useMemo(() => {
    const map: Record<string, string> = {};
    for (const c of detail?.sku_choices ?? []) map[c.label] = c.name;
    return map;
  }, [detail]);
  const nameOf = (label: string | null) => (label ? names[label] ?? label : "Unrecognized");

  const boxes = useMemo(() => detail?.ai_boxes ?? [], [detail]);
  const region = useMemo(() => {
    if (!size) return null;
    const frameBoxes: Box[] = boxes.map((b) => b.box);
    return zoomed ? focusRegion(frameBoxes, size.w, size.h) : { x: 0, y: 0, w: size.w, h: size.h };
  }, [size, zoomed, boxes]);
  const fontSize = region ? region.w / 50 : 0;
  const totals = useMemo(() => totalsBySku(boxes, labels, missed), [boxes, labels, missed]);
  const missedGroupName = (lookAlikes?: string[]) =>
    detail?.missed_groups?.find((g) => g.look_alikes.join() === lookAlikes?.join())?.name ?? "Flavour not visible";
  const modelTotals = showsModelTotals(boxes); // a box without a suggestion has no name to count under
  // the highlighted box, enlarged at the top of the side panel: a can's flavour can be read there (spec 4.8)
  const activeRow = boxes.find((b) => b.box_id === activeBox) ?? null;
  const closeUp = activeRow && size ? closeUpRegion(activeRow.box, size.w, size.h) : null;
  const saveAllowed = detail !== null && canSave(boxes, labels, missesChecked) && !busy;

  const setVerdict = (boxId: number, verdict: Verdict | null) => {
    setActiveBox(boxId);
    setLabels((prev) => ({ ...prev, [boxId]: { verdict, trueSku: prev[boxId]?.trueSku ?? null } }));
  };
  const setTrueSku = (boxId: number, sku: string) =>
    setLabels((prev) => ({ ...prev, [boxId]: { verdict: "wrong_sku", trueSku: sku || null } }));
  // a flavour picked for a box without a suggestion, then on to the next box without a verdict
  const pickFlavour = (boxId: number, sku: string) => {
    const next = { ...labels, [boxId]: { verdict: "wrong_sku" as Verdict, trueSku: sku } };
    setLabels(next);
    setActiveBox(nextUnjudged(boxes, next, boxId) ?? boxId);
  };

  const onCanvasClick = (e: React.MouseEvent<SVGSVGElement>) => {
    const target = e.target as Element;
    if (target.closest("[data-box]") || target.closest("[data-missed]")) return;
    const svg = svgRef.current;
    const ctm = svg?.getScreenCTM();
    if (!svg || !ctm) return;
    const pt = new DOMPoint(e.clientX, e.clientY).matrixTransform(ctm.inverse());
    setPendingPoint({ x: pt.x, y: pt.y });
  };

  const goNext = (length: number = queue.length) => {
    if (index + 1 >= length) {
      onClose();
      return;
    }
    setDetail(null);
    setSize(null);
    setLabels({});
    setMissed([]);
    setMissesChecked(false);
    setAsKey(false);
    setActiveBox(null);
    setPendingPoint(null);
    setSkipping(false);
    setMessage(null);
    reloadedRef.current = false;
    setIndex(index + 1);
  };

  const save = async () => {
    if (!detail || !saveAllowed) return;
    setBusy(true);
    try {
      await api.saveAudit(detail.audit_id, toPayload(labels, missed));
      if (isAdmin && asKey) {
        try {
          await api.setAnswerKey(detail.audit_id, true);
        } catch (err) {
          // the labels are saved; the frame stays on screen so the reason can be read
          onChanged();
          setAsKey(false);
          setMessage(`Saved, but not marked as an answer key: ${err instanceof Error ? err.message : String(err)}`);
          return;
        }
      }
      // frames that entered the queue since this session began (the hourly rule's, or one put there for this
      // labeller) come next, so the session does not end while something waits
      let next = queue;
      if (followQueue) {
        try {
          next = withArrivals(queue, index, (await api.listAudits("pending", 0)).items);
          if (next !== queue) setQueue(next);
        } catch {
          // the list as it was: the save itself went through
        }
      }
      onChanged();
      goNext(next.length);
    } catch (err) {
      setMessage(`Not saved: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusy(false);
    }
  };

  const skip = async () => {
    if (!detail) return;
    setBusy(true);
    try {
      await api.skipAudit(detail.audit_id, skipReason, skipNote);
      onChanged();
      goNext();
    } catch (err) {
      setMessage(`Not skipped: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setBusy(false);
    }
  };

  // Keys: Escape closes; 1 to 4 judge the highlighted box and move to the next one without a verdict (a box marked
  // wrong stays highlighted, for its right SKU); Enter saves once Save is allowed. Typing in a field is left alone.
  const saveRef = useRef<() => void>(() => undefined);
  useEffect(() => {
    saveRef.current = () => void save();
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      const el = e.target as HTMLElement | null;
      const typing =
        el !== null &&
        (el.tagName === "SELECT" || el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && (el as HTMLInputElement).type !== "checkbox"));
      if (typing || skipping || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "Enter") {
        if (!saveAllowed) return;
        e.preventDefault(); // a focused button must not also be pressed
        saveRef.current();
        return;
      }
      const box = boxes.find((b) => b.box_id === activeBox);
      if (!box) return;
      // Q, W, E…: the flavour of a box without a suggestion, then the next box
      const flavour = flavourForKey(e.key, box);
      if (flavour) {
        e.preventDefault();
        const picked = { ...labels, [box.box_id]: { verdict: "wrong_sku" as Verdict, trueSku: flavour } };
        setLabels(picked);
        setActiveBox(nextUnjudged(boxes, picked, box.box_id) ?? box.box_id);
        return;
      }
      const verdict = verdictForKey(e.key, box.needs_flavour);
      if (!verdict) return;
      e.preventDefault();
      const next = { ...labels, [box.box_id]: { verdict, trueSku: labels[box.box_id]?.trueSku ?? null } };
      setLabels(next);
      if (verdict !== "wrong_sku") setActiveBox(nextUnjudged(boxes, next, box.box_id) ?? box.box_id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, boxes, labels, activeBox, saveAllowed, skipping]);

  const rest = restCount(boxes, labels);

  return createPortal(
    <div
      data-audit-labeler
      role="dialog"
      aria-modal="true"
      aria-label="Label a frame"
      className="fixed inset-0 z-[60] flex flex-col bg-black/85"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111827] px-5 py-3 text-white">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px]">
          <span className="font-semibold">
            Frame {Math.min(index + 1, queue.length)} of {queue.length}
          </span>
          {detail && (
            <>
              <span className="font-semibold">
                {detail.purpose === "compare"
                  ? "Comparison frame — a frame a candidate model version read differently; never scored"
                  : detail.purpose === "review"
                  ? "Review frame — machine-unsure cans; your choice teaches the auto-labeller, never scored"
                  : detail.purpose === "training"
                    ? "Training frame — teaches the flavour gallery, never scored"
                    : "Scoring frame — counts in the accuracy numbers"}
              </span>
              {isAdmin && (
                <>
                  <span className="font-mono text-[12px]">{detail.capture_id}</span>
                  <span className="text-white/70">{detail.capture_timestamp}</span>
                  <span className="text-white/70">Model {detail.model_version}</span>
                </>
              )}
              <span>
                {boxes.length} {boxes.length === 1 ? "box" : "boxes"}
              </span>
            </>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setZoomed((z) => !z)}
            className="inline-flex items-center gap-1.5 rounded-[6px] border border-white/25 px-2.5 py-1 text-[12px] font-medium hover:bg-white/10 cursor-pointer"
          >
            {zoomed ? <Maximize2 className="h-3.5 w-3.5" /> : <ZoomIn className="h-3.5 w-3.5" />}
            {zoomed ? "Full frame" : "Zoom to boxes"}
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close labelling"
            className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-white/10 cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {message && (
        <p data-labeler-message className="bg-[#FFF7ED] px-5 py-2 text-[12.5px] text-[#7C2D12]">
          {message}
        </p>
      )}

      <p data-rule-a className="bg-[#F3F4F6] px-5 py-2 text-[12.5px] text-[#1F2937]">
        <b>Rule B</b> — count every unit of the store&apos;s shelf plan (can, carton, pack) whose face, lid or top
        shows enough to tell the product. Mark <b>Out of scope</b>: units almost fully hidden, units whose product you
        can&apos;t tell.
      </p>

      <div className="flex min-h-0 flex-1 flex-col gap-3 p-3 lg:flex-row">
        <div className="flex min-h-[300px] flex-1 items-center justify-center">
          {detail && region && size ? (
            <svg
              ref={svgRef}
              data-labeler-frame
              viewBox={`${region.x} ${region.y} ${region.w} ${region.h}`}
              preserveAspectRatio="xMidYMid meet"
              className="h-full w-full cursor-crosshair"
              onClick={onCanvasClick}
              role="img"
              aria-label={`Frame with ${boxes.length} boxes`}
            >
              <image href={detail.frame_url ?? ""} x={0} y={0} width={size.w} height={size.h} />
              {boxes.map((b) => {
                const style = styleOf(b, labels[b.box_id]?.verdict ?? null);
                const [x, y, w, h] = b.box;
                return (
                  <g
                    key={b.box_id}
                    data-box={b.box_id}
                    className="cursor-pointer"
                    onClick={() => setVerdict(b.box_id, nextVerdict(labels[b.box_id]?.verdict ?? null, b.needs_flavour))}
                  >
                    <rect x={x} y={y} width={w} height={h} fill={style.color} fillOpacity={0.12}
                      stroke={style.color} strokeWidth={activeBox === b.box_id ? 5 : 3}
                      strokeDasharray={activeBox === b.box_id ? "7 4" : undefined} vectorEffect="non-scaling-stroke" />
                    <text x={x} y={Math.max(y - fontSize * 0.3, fontSize)} fontSize={fontSize} fontWeight={700}
                      fill={style.color} stroke="#FFFFFF" strokeWidth={fontSize / 6} paintOrder="stroke">
                      {b.needs_flavour ? `${b.box_id}?` : b.box_id}
                    </text>
                  </g>
                );
              })}
              {missed.map((m, i) => (
                <g
                  key={`${i}-${m.x}-${m.y}`}
                  data-missed={i}
                  className="cursor-pointer"
                  onClick={() => setMissed((prev) => prev.filter((_, j) => j !== i))}
                >
                  {m.sku_id === null && (
                    <title>{missedGroupName(m.look_alikes)}</title>
                  )}
                  <circle
                    cx={m.x}
                    cy={m.y}
                    r={fontSize * 0.45}
                    fill={MISSED_COLOR}
                    stroke="#FFFFFF"
                    strokeWidth={2}
                    vectorEffect="non-scaling-stroke"
                  />
                  {m.sku_id === null && (
                    <text x={m.x} y={m.y} fontSize={fontSize * 0.6} fontWeight={700} fill="#FFFFFF"
                      textAnchor="middle" dominantBaseline="central" pointerEvents="none">
                      ?
                    </text>
                  )}
                </g>
              ))}
              {pendingPoint && (
                <circle cx={pendingPoint.x} cy={pendingPoint.y} r={fontSize * 0.45} fill="none"
                  stroke={MISSED_COLOR} strokeWidth={3} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
              )}
            </svg>
          ) : (
            <p className="text-[13px] text-white/70">{detail ? "Loading frame…" : "Loading…"}</p>
          )}
        </div>

        <aside className="flex w-full shrink-0 flex-col gap-3 overflow-y-auto rounded-[12px] bg-white p-4 text-[13px] lg:w-[360px]">
          {detail && size && activeRow && closeUp && (
            <section data-close-up className="sticky top-0 z-10 -mx-4 -mt-4 bg-white px-4 pb-2 pt-4">
              <p className="mb-1 text-[12px] font-semibold text-[#374151]">Box #{activeRow.box_id} · close-up</p>
              <svg
                viewBox={`${closeUp.x} ${closeUp.y} ${closeUp.w} ${closeUp.h}`}
                preserveAspectRatio="xMidYMid meet"
                className="h-[min(300px,35vh)] w-full rounded-[8px] bg-black"
                role="img"
                aria-label={`Close-up of box ${activeRow.box_id}`}
              >
                <image href={detail.frame_url ?? ""} x={0} y={0} width={size.w} height={size.h} />
                <rect
                  x={activeRow.box[0]}
                  y={activeRow.box[1]}
                  width={activeRow.box[2]}
                  height={activeRow.box[3]}
                  fill="none"
                  stroke={styleOf(activeRow, labels[activeRow.box_id]?.verdict ?? null).color}
                  strokeWidth={2}
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
            </section>
          )}
          <p className="text-[12px] leading-snug text-[#6B7280]">
            Click a box to cycle <b className="text-[#16A34A]">Right</b> → <b className="text-[#DC2626]">Wrong SKU</b> →{" "}
            <b className="text-[#7C3AED]">Not our SKU</b> → <b className="text-[#6B7280]">Out of scope</b>. Click empty shelf to add a unit the model missed; click an
            orange dot to remove it.
            {(detail?.missed_groups?.length ?? 0) > 0 && (
              <> A can that is covered (under a bag, behind a tub or a net) is still on the shelf: mark it too. Only its lid shows? Pick its brand&apos;s &apos;— flavour not visible&apos; choice.</>
            )}
            <span data-labeler-keys className="mt-1 block">
              Keys: <b>1</b> Right · <b>2</b> Wrong SKU · <b>3</b> Not our SKU · <b>4</b> Out of scope for the highlighted
              box · <b>Enter</b> saves.
            </span>
            {detail?.ai_boxes.some((b) => b.needs_flavour) && (
              <> Products that come in several flavours show no name: pick the flavour you see (keys Q, W, E…).</>
            )}
          </p>

          {pendingPoint && (
            <div data-missed-picker className="rounded-[8px] border border-[#FED7AA] bg-[#FFF7ED] p-2.5">
              <p className="mb-1.5 font-medium">Which SKU did the model miss here?</p>
              <div className="flex gap-2">
                <select
                  aria-label="Missed SKU"
                  className="min-w-0 flex-1 rounded-[6px] border border-black/15 px-2 py-1"
                  defaultValue=""
                  onChange={(e) => {
                    const point = missedPointFor(e.target.value, detail?.missed_groups ?? [], pendingPoint);
                    if (!point) return;
                    setMissed((prev) => [...prev, point]);
                    setPendingPoint(null);
                  }}
                >
                  <option value="">Choose…</option>
                  {(detail?.missed_groups ?? []).map((g, i) => (
                    <option key={g.name} value={`group:${i}`}>
                      {g.name}
                    </option>
                  ))}
                  {detail?.sku_choices.map((c) => (
                    <option key={c.label} value={c.label}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <button type="button" onClick={() => setPendingPoint(null)}
                  className="rounded-[6px] px-2 py-1 text-[12px] text-[#6B7280] hover:bg-black/5 cursor-pointer">
                  Cancel
                </button>
              </div>
            </div>
          )}

          <section>
            <h3 className="mb-1.5 text-[12px] font-semibold uppercase tracking-wide text-[#6B7280]">Model boxes</h3>
            {boxes.length === 0 && <p className="text-[#6B7280]">The model drew no box on this frame.</p>}
            {rest > 0 && (
              <button
                type="button"
                data-mark-rest
                title="Every box that has no verdict yet is marked Right; change the ones that are not"
                onClick={() => setLabels((prev) => markRestCorrect(boxes, prev))}
                className="mb-1.5 w-full rounded-[8px] border border-[#16A34A] bg-[#F0FDF4] px-2 py-1.5 text-[12.5px] font-semibold text-[#166534] hover:bg-[#DCFCE7] cursor-pointer"
              >
                {rest === boxes.length ? `Mark all ${rest} right` : `Mark the other ${rest} right`}
              </button>
            )}
            <ul className="flex flex-col gap-1.5">
              {boxes.map((b) => {
                const label = labels[b.box_id];
                const verdict = label?.verdict ?? null;
                return (
                  <li
                    key={b.box_id}
                    data-box-row={b.box_id}
                    data-active-box={activeBox === b.box_id ? "" : undefined}
                    onClick={() => setActiveBox(b.box_id)}
                    className={`rounded-[8px] border p-2 ${
                      activeBox === b.box_id ? "border-[#111827] ring-1 ring-[#111827]" : "border-black/10"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate">
                        <b>#{b.box_id}</b> {b.needs_flavour ? "? no suggestion" : nameOf(b.sku_id)}{" "}
                        {!b.needs_flavour && <span className="text-[#6B7280]">· {b.conf.toFixed(2)}</span>}
                      </span>
                      <span className="shrink-0 text-[11.5px] font-semibold" style={{ color: styleOf(b, verdict).color }}>
                        {styleOf(b, verdict).label}
                      </span>
                    </div>
                    <div className="mt-1.5 flex gap-1">
                      {(["correct", "wrong_sku", "not_product", "out_of_scope"] as Verdict[])
                        .filter((v) => !(b.needs_flavour && v === "correct"))
                        .map((v) => (
                        <button
                          key={v}
                          type="button"
                          data-verdict={v}
                          onClick={() => setVerdict(b.box_id, v)}
                          className={`flex-1 rounded-[6px] border px-1.5 py-0.5 text-[11.5px] cursor-pointer ${
                            verdict === v ? "text-white" : "bg-white text-black/70 hover:bg-black/5"
                          }`}
                          style={verdict === v ? { background: styleOf(b, v).color, borderColor: styleOf(b, v).color } : undefined}
                        >
                          {styleOf(b, v).label}
                        </button>
                      ))}
                    </div>
                    {b.needs_flavour && b.look_alikes && b.look_alikes.length > 0 && (
                      <div data-flavour-picks className="mt-1.5 grid grid-cols-2 gap-1">
                        {b.look_alikes.map((sku, i) => {
                          const picked = verdict === "wrong_sku" && label?.trueSku === sku;
                          return (
                            <button
                              key={sku}
                              type="button"
                              data-flavour={sku}
                              onClick={(e) => {
                                e.stopPropagation(); // the row's own click would keep this box highlighted
                                pickFlavour(b.box_id, sku);
                              }}
                              className={`truncate rounded-[6px] border px-1.5 py-0.5 text-left text-[11.5px] cursor-pointer ${
                                picked ? "text-white" : "border-black/15 bg-white text-black/70 hover:bg-black/5"
                              }`}
                              style={picked ? { background: VERDICT_STYLE.flavour.color, borderColor: VERDICT_STYLE.flavour.color } : undefined}
                            >
                              {FLAVOUR_KEYS[i] ? `${FLAVOUR_KEYS[i].toUpperCase()} · ` : ""}
                              {nameOf(sku)}
                            </button>
                          );
                        })}
                      </div>
                    )}
                    {verdict === "wrong_sku" && (
                      <select
                        aria-label={b.needs_flavour ? `Flavour for box ${b.box_id}` : `Right SKU for box ${b.box_id}`}
                        className="mt-1.5 w-full rounded-[6px] border border-black/15 px-2 py-1"
                        value={label?.trueSku ?? ""}
                        onChange={(e) => setTrueSku(b.box_id, e.target.value)}
                      >
                        <option value="">{b.needs_flavour ? "Which flavour?" : "What is it really?"}</option>
                        {detail?.sku_choices
                          .filter((c) => c.label !== b.sku_id)
                          .map((c) => (
                            <option key={c.label} value={c.label}>
                              {c.name}
                            </option>
                          ))}
                      </select>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>

          <section>
            <h3 className="mb-1.5 text-[12px] font-semibold uppercase tracking-wide text-[#6B7280]">Per SKU</h3>
            {Object.keys(totals).length === 0 ? (
              <p className="text-[#6B7280]">Nothing counted yet.</p>
            ) : (
              <table data-labeler-totals className="w-full text-left">
                <thead className="text-[11.5px] text-[#6B7280]">
                  <tr>
                    <th className="font-medium">SKU</th>
                    {modelTotals && <th className="w-14 text-right font-medium">Model</th>}
                    <th className="w-14 text-right font-medium">Truth</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(totals).map(([sku, t]) => (
                    <tr key={sku} className={modelTotals && t.model !== t.truth ? "text-[#B91C1C]" : ""}>
                      <td className="truncate py-0.5">{nameOf(sku)}</td>
                      {modelTotals && <td className="text-right">{t.model}</td>}
                      <td className="text-right">{t.truth}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {!modelTotals && (
              <p data-truth-only className="mt-1 text-[11.5px] text-[#6B7280]">
                Boxes without a suggestion count in Truth only.
              </p>
            )}
          </section>

          {skipping ? (
            <div className="flex flex-col gap-2 rounded-[8px] border border-black/10 p-2.5">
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
                  className="flex-1 rounded-[8px] bg-[#111827] px-3 py-1.5 font-semibold text-white disabled:opacity-40 cursor-pointer">
                  Skip this frame
                </button>
                <button type="button" onClick={() => setSkipping(false)}
                  className="rounded-[8px] px-3 py-1.5 text-[#6B7280] hover:bg-black/5 cursor-pointer">
                  Back
                </button>
              </div>
            </div>
          ) : (
            <div className="mt-auto flex flex-wrap gap-2 pt-1">
              <label className="flex w-full items-start gap-2 text-[12.5px]">
                <input
                  type="checkbox"
                  data-misses-checked
                  checked={missesChecked}
                  onChange={(e) => setMissesChecked(e.target.checked)}
                  className="mt-0.5 cursor-pointer"
                />
                <span>I checked for cans the model missed (click the shelf to add them)</span>
              </label>
              {isAdmin && (
                <label className="flex w-full items-start gap-2 text-[12.5px]">
                  <input
                    type="checkbox"
                    data-answer-key
                    checked={asKey}
                    onChange={(e) => setAsKey(e.target.checked)}
                    className="mt-0.5 cursor-pointer"
                  />
                  <span>Use as answer key (I checked every unit)</span>
                </label>
              )}
              <button
                type="button"
                data-save
                disabled={!saveAllowed}
                onClick={() => void save()}
                title={saveAllowed ? undefined : "Judge every box, pick the right SKU for wrong ones, and tick the missed-cans check"}
                className="flex-1 rounded-[8px] bg-[#EE730A] px-3 py-2 font-semibold text-white disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
              >
                {busy ? "Saving…" : "Save"}
              </button>
              <button type="button" disabled={!detail || busy} onClick={() => setSkipping(true)}
                className="rounded-[8px] border border-black/15 px-3 py-2 font-medium hover:bg-black/5 disabled:opacity-40 cursor-pointer">
                Skip…
              </button>
              <button type="button" onClick={() => goNext()}
                className="rounded-[8px] px-3 py-2 text-[#6B7280] hover:bg-black/5 cursor-pointer">
                Next
              </button>
            </div>
          )}
        </aside>
      </div>
    </div>,
    document.body
  );
}
