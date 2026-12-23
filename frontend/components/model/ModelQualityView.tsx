"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Tag } from "lucide-react";
import { useAuth } from "@/lib/auth";
import {
  createApiClient,
  type ApiAuditListItem,
  type ApiModelHealthItem,
  type ApiModelSummary,
  type ApiMyLabels,
} from "@/lib/api";
import {
  KPI_ORDER,
  PER_SKU_NOTE,
  keptText,
  kpiCiText,
  kpiDisplay,
  missedNoFlavourLines,
  myLabelsText,
  pct,
  type Tone,
} from "@/lib/model-ui";
import type { HealthMetric } from "@/lib/health-ui";
import { relabelQueue } from "@/lib/audit-labeling";
import { runStatus, type RunStatus } from "@/lib/model-status";
import { LabelStudio } from "@/components/label/LabelStudio";
import { LabellerAgreement } from "./LabellerAgreement";
import { LiveHealth } from "./LiveHealth";
import { ModelVersions } from "./ModelVersions";
import { CARD, PerSkuTable, PeriodCard, PresenceCard } from "./ModelTables";
import { Skeleton } from "@/components/ui/Skeleton";

const RANGES: { days: number; label: string }[] = [
  { days: 7, label: "Last 7 days" },
  { days: 30, label: "Last 30 days" },
  { days: 0, label: "All time" },
];
const TONE: Record<Tone, string> = { met: "var(--success-text)", missed: "var(--danger-text)", none: "var(--text-muted)" };
// the dot before "Camera and worker": green while images arrive, amber when they stopped in opening hours
const RUN_DOT: Record<RunStatus["tone"], string> = {
  running: "var(--success-text)",
  quiet: "var(--text-muted)",
  stopped: "var(--cta-bg)",
  none: "var(--text-muted)",
};

/**
 * The Model page: Datagent's 12 KPIs from frames the team labelled, each SKU both ways (named right, found right),
 * the confusion matrix, present or absent, the time of day, the daily trend and the live health of the last 7 days.
 * Intervals are 95% from resampling whole frames. Specs docs/superpowers/specs/2026-11-23-model-quality-page-design.md
 * and 2026-11-24-reliability-design.md (1.2c).
 */
export function ModelQualityView() {
  const { isLoading: authLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const allowed = isApproved && hasGroup("team_admin", "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const [days, setDays] = useState(7);
  const [version, setVersion] = useState("all");
  const [summary, setSummary] = useState<ApiModelSummary | null>(null);
  const [health, setHealth] = useState<ApiModelHealthItem[] | null>(null);
  const [pending, setPending] = useState<ApiAuditListItem[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  // per store: whether its camera, hub and worker run, read from the time of its latest image
  const [runLines, setRunLines] = useState<{ storeId: string; status: RunStatus }[]>([]);
  const [flagThreshold, setFlagThreshold] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [labelling, setLabelling] = useState<string[] | null>(null);
  const [healthMetric, setHealthMetric] = useState<HealthMetric>("conf_median");
  const [reloadKey, setReloadKey] = useState(0); // bumped after a save or a skip
  const [findingOldFrames, setFindingOldFrames] = useState(false);
  const [loadedModelKey, setLoadedModelKey] = useState<string>("");
  const modelKey = `${days}|${version}|${reloadKey}`;
  // what the signed-in labeller labelled and where it is; the line is left out when it cannot be read
  const [myLabels, setMyLabels] = useState<ApiMyLabels | null>(null);

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    api
      .getMyLabels()
      .then((res) => {
        if (!cancelled) setMyLabels(res);
      })
      .catch(() => {
        if (!cancelled) setMyLabels(null);
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, api, reloadKey]);

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    Promise.all([api.getModelSummary(days, version), api.getModelHealth(7), api.listAudits("pending", 0)])
      .then(([s, h, p]) => {
        if (cancelled) return;
        setSummary(s);
        setHealth(h.items);
        setPending(p.items);
        setError(null);
        setLoadedModelKey(modelKey);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : String(err));
          setLoadedModelKey(modelKey);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, api, days, version, reloadKey, modelKey]);

  const modelLoading = allowed && loadedModelKey !== modelKey;

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    api
      .getProducts()
      .then((res) => {
        if (cancelled) return;
        const map: Record<string, string> = {};
        for (const p of res.items) if (p.model_alias) map[p.model_alias] = p.sku_name;
        setNames(map);
        setFlagThreshold(res.flag_threshold ?? null);
      })
      .catch(() => undefined); // names are a nicety: model labels are shown instead
    api
      .getStores()
      .then((res) => {
        if (cancelled) return;
        const now = new Date();
        setRunLines(res.items.map((store) => ({ storeId: store.store_id, status: runStatus(store, now) })));
      })
      .catch(() => undefined); // without it the page still has Live health below
    return () => {
      cancelled = true;
    };
  }, [allowed, api, reloadKey]);

  const nameOf = (label: string) =>
    ({ UNRECOGNIZED: "Unrecognized", MISSED: "Missed by model", NOT_PRODUCT: "Not our SKU", OTHER_GOODS: "Other goods" } as Record<string, string>)[label] ??
    summary?.sku_names?.[label] ?? // every label, also the ones the product list no longer shows
    names[label] ??
    label;

  if (authLoading) {
    return (
      <div className="mx-auto w-full max-w-[1200px] space-y-6 px-5 py-7 md:px-8">
        <div className="border-b border-[var(--border-subtle)] pb-5">
          <Skeleton className="h-[26px] w-[120px]" />
          <Skeleton className="mt-2 h-[14px] w-[260px]" />
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 12 }).map((_, i) => (
            <div key={i} className={`${CARD} p-4`}>
              <Skeleton className="h-[13px] w-[72%]" />
              <Skeleton className="mt-3 h-[28px] w-[46%]" />
              <Skeleton className="mt-2 h-[11px] w-[64%]" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (!isApproved || !allowed) {
    return (
      <div className="mx-auto w-full max-w-[1200px] space-y-6 px-5 py-7 md:px-8">
        <h1 className="border-b border-[var(--border-subtle)] pb-5 text-[24px] font-medium tracking-[-0.02em] text-[var(--text-primary)]">
          Model
        </h1>
        <p data-model-denied className="text-[14px] text-[var(--text-secondary)]">
          The Model page is for the team that runs the model. Sign in with a team account to label frames and see
          how the model scores.
        </p>
      </div>
    );
  }

  // "Relabel them": the frames labelled before rule B in this range, read on click (no extra call on page load) and
  // opened in the labeller with their saved verdicts; saving stores them under rule B and the note's count drops
  const relabelOldFrames = () => {
    setFindingOldFrames(true);
    api
      .listAudits("done", days, { oldRule: true })
      .then((res) => {
        const ids = relabelQueue(res.items);
        if (ids.length > 0) setLabelling(ids);
        else setReloadKey((k) => k + 1); // relabelled meanwhile: reload, and the note goes
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setFindingOldFrames(false));
  };

  const versions = summary?.model_versions ?? [];

  return (
    <div className="mx-auto w-full max-w-[1200px] space-y-6 px-5 py-7 md:px-8">
      <header className="flex flex-wrap items-end justify-between gap-3 border-b border-[var(--border-subtle)] pb-5">
        <div>
          <h1 className="text-[24px] font-medium leading-tight tracking-[-0.02em] text-[var(--text-primary)]">
            Model
          </h1>
          <p className="mt-1 text-[12.5px] text-[var(--text-muted)]">
            Datagent&apos;s Accuracy Report from frames the team labelled
            {summary ? ` · ${summary.n_audits} labelled ${summary.n_audits === 1 ? "frame" : "frames"}` : ""}
          </p>
          {summary && keptText(summary.kept) && (
            <p data-kept-answers className="mt-0.5 text-[12px] text-[var(--text-muted)]">
              {keptText(summary.kept)}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[13px]">
          <select
            aria-label="Model version"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13px] text-[var(--text-primary)] focus:border-[var(--text-muted)] focus:outline-none [color-scheme:light] dark:[color-scheme:dark]"
          >
            <option value="all">All versions</option>
            {versions.map((v) => (
              <option key={v} value={v}>
                {v === "unknown" ? "Before versions were recorded" : v}
              </option>
            ))}
          </select>
          <select
            aria-label="Range"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="h-9 rounded-xl border border-[var(--border-strong)] bg-[var(--surface-subtle)] px-3 text-[13px] text-[var(--text-primary)] focus:border-[var(--text-muted)] focus:outline-none [color-scheme:light] dark:[color-scheme:dark]"
          >
            {RANGES.map((r) => (
              <option key={r.days} value={r.days}>
                {r.label}
              </option>
            ))}
          </select>
          <Link
            href="/label"
            data-label-frames
            className="inline-flex h-9 items-center justify-center gap-2 rounded-full bg-[var(--cta-bg)] px-4 text-[13px] font-medium text-white transition-colors hover:bg-[var(--cta-hover)] active:bg-[var(--cta-active)]"
          >
            <Tag className="h-4 w-4" />
            Label frames ({pending.length} pending)
          </Link>
        </div>
      </header>

      {myLabels && (
        <div data-my-labels className="flex flex-col gap-1 text-[12.5px] leading-[1.5] text-[var(--text-secondary)]">
          {myLabelsText(myLabels).map((line) => (
            <p key={line}>{line}</p>
          ))}
        </div>
      )}

      {(runLines.length > 0 || flagThreshold !== null) && (
        <div className="flex flex-col gap-1 text-[12.5px] leading-[1.5] text-[var(--text-secondary)]">
          {runLines.map(({ storeId, status }) => (
            <p key={storeId} data-run-status data-tone={status.tone} className="flex items-start gap-2">
              <span
                aria-hidden="true"
                className="mt-[6px] h-[8px] w-[8px] shrink-0 rounded-full"
                style={{ backgroundColor: RUN_DOT[status.tone] }}
              />
              <span>
                <span className="font-medium text-[var(--text-primary)]">Camera and worker, {storeId}:</span> {status.text}
              </span>
            </p>
          ))}
          {flagThreshold !== null && (
            <p data-flag-threshold className="text-[12px] text-[var(--text-muted)]">
              Readings under {flagThreshold.toFixed(2)} confidence, or with no SKU matched, are flagged for review.
            </p>
          )}
        </div>
      )}

      <ModelVersions
        load={api.getModelVersions}
        send={api.requestModelVersion}
        isAdmin={hasGroup("team_admin")}
        names={{ ...names, ...(summary?.sku_names ?? {}) }}
      />

      {hasGroup("team_admin") && (
        <LabellerAgreement load={api.getLabellers} setKey={api.setAnswerKey} reloadKey={reloadKey} />
      )}

      {error && (
        <p className="rounded-xl bg-[var(--danger-bg)] px-3.5 py-2.5 text-[13px] text-[var(--danger-text)]">{error}</p>
      )}

      {summary && summary.old_rule_frames > 0 && (
        <div
          data-old-rule-frames
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--cta-bg)]/25 bg-[var(--cta-soft-bg)] px-3.5 py-2.5 text-[13px] text-[var(--cta-soft-text)]"
        >
          <p>
            {summary.old_rule_frames === 1
              ? "1 frame was labelled before rule B — relabel it so the numbers follow one rule"
              : `${summary.old_rule_frames} frames were labelled before rule B — relabel them so the numbers follow one rule`}
          </p>
          <button
            type="button"
            data-relabel-old-frames
            disabled={findingOldFrames}
            onClick={relabelOldFrames}
            className="inline-flex h-8 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--canvas-bg)] px-3.5 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
          >
            {findingOldFrames ? "Opening…" : summary.old_rule_frames === 1 ? "Relabel it" : "Relabel them"}
          </button>
        </div>
      )}

      <section>
        <h2 className="mb-3 text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">Datagent KPIs</h2>
        {summary && summary.out_of_scope_share.n > 0 && (
          <p data-out-of-scope-share className="mb-3 text-[13px] text-[var(--text-secondary)]">
            Out of scope boxes: {pct(summary.out_of_scope_share.value)} of {summary.out_of_scope_share.n} boxes
          </p>
        )}
        {summary && summary.n_audits === 0 && (
          <p data-no-labels className="mb-3 text-[13px] text-[var(--text-secondary)]">
            No labelled frames yet. Label the sampled frames to fill these numbers.
          </p>
        )}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {modelLoading
            ? KPI_ORDER.map(({ name }) => (
                <div key={name} className={`${CARD} p-4`}>
                  <Skeleton className="h-[13px] w-[72%]" />
                  <Skeleton className="mt-3 h-[28px] w-[46%]" />
                  <Skeleton className="mt-2 h-[11px] w-[58%]" />
                  <Skeleton className="mt-1.5 h-[11px] w-[70%]" />
                </div>
              ))
            : KPI_ORDER.map(({ name, label, hint }) => {
                const kpi = summary?.kpis[name];
                const shown = kpi ? kpiDisplay(name, kpi) : { text: "—", targetText: "", tone: "none" as Tone };
                const ci = kpi ? kpiCiText(name, kpi.ci) : "";
                return (
                  <div key={name} data-kpi={name} title={hint} className={`${CARD} p-4`}>
                    <p className="text-[12.5px] font-medium leading-snug text-[var(--text-secondary)]">{label}</p>
                    <p
                      data-kpi-value
                      className="mt-2 text-[28px] font-semibold leading-none tracking-[-0.025em] tabular-nums"
                      style={{ color: TONE[shown.tone] }}
                    >
                      {shown.text}
                    </p>
                    {ci && (
                      <p data-kpi-ci className="mt-1.5 text-[11.5px] text-[var(--text-muted)]">
                        {ci}
                      </p>
                    )}
                    <p className="mt-1.5 text-[11.5px] text-[var(--text-muted)]">
                      Target {shown.targetText}
                      {kpi && kpi.n > 0 ? ` · n = ${kpi.n}` : ""}
                    </p>
                    {name === "minor_error_rate" && kpi && (
                      <p className="text-[11.5px] text-[var(--text-muted)]">Exact + minor {pct(kpi.exact_or_minor)}</p>
                    )}
                  </div>
                );
              })}
        </div>
      </section>

      <section className={`${CARD} p-5`}>
        <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">Per SKU</h2>
        <p className="mb-3 mt-1 max-w-[110ch] text-[12px] leading-[1.5] text-[var(--text-muted)]">{PER_SKU_NOTE}</p>
        {!summary || summary.per_sku.length === 0 ? (
          <p className="text-[13px] text-[var(--text-muted)]">—</p>
        ) : (
          <PerSkuTable rows={summary.per_sku} nameOf={nameOf} />
        )}
        {missedNoFlavourLines(summary?.missed_flavour_not_visible).map((line) => (
          <p key={line} className="mt-2 text-[12px] text-[var(--text-muted)]">
            {line}
          </p>
        ))}
      </section>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <section className={`${CARD} p-5`}>
          <h2 className="mb-3 text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">
            Confusion (model → truth)
          </h2>
          {!summary || summary.confusion.rows.length === 0 ? (
            <p className="text-[13px] text-[var(--text-muted)]">—</p>
          ) : (
            <div className="overflow-x-auto">
              <table data-confusion className="text-[12px] text-[var(--text-primary)]">
                <thead>
                  <tr>
                    <th className="p-1.5 text-left font-medium text-[var(--text-muted)]">Model said ↓ / truth →</th>
                    {summary.confusion.cols.map((c) => (
                      <th key={c} className="max-w-[90px] p-1.5 text-center font-medium text-[var(--text-muted)]">
                        {nameOf(c)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {summary.confusion.rows.map((r) => (
                    <tr key={r}>
                      <th className="p-1.5 text-left font-medium text-[var(--text-secondary)]">{nameOf(r)}</th>
                      {summary.confusion.cols.map((c) => {
                        const n = summary.confusion.cells[`${r}|${c}`] ?? 0;
                        const right = r === c || (r === "UNRECOGNIZED" && c === "OTHER_GOODS");
                        const bg =
                          n === 0
                            ? "transparent"
                            : right
                              ? `rgba(34,197,94,${Math.min(0.16 + n * 0.07, 0.45)})`
                              : `rgba(239,68,68,${Math.min(0.16 + n * 0.07, 0.45)})`;
                        return (
                          <td key={c} className="min-w-[42px] rounded-[4px] p-1.5 text-center tabular-nums" style={{ background: bg }}>
                            {n || ""}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {summary?.presence && <PresenceCard presence={summary.presence} checkLevel={summary.check_level} />}
      </div>

      {summary?.by_period && (
        <PeriodCard periods={summary.by_period} skus={summary.per_sku.map((r) => r.sku_id)} nameOf={nameOf} />
      )}

      <section className={`${CARD} p-5`}>
        <h2 className="mb-3 text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">By day</h2>
        {!summary || summary.by_day.length === 0 ? (
          <p className="text-[13px] text-[var(--text-muted)]">—</p>
        ) : (
          <div className="h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={summary.by_day.map((d) => ({
                  day: d.day.slice(5),
                  identification: d.overall_identification_accuracy === null ? null : d.overall_identification_accuracy * 100,
                  exactOrMinor: d.exact_or_minor_rate === null ? null : d.exact_or_minor_rate * 100,
                  frames: d.audits,
                }))}
                margin={{ top: 8, right: 16, left: 0, bottom: 0 }}
              >
                <CartesianGrid stroke="var(--border-subtle)" />
                <XAxis
                  dataKey="day"
                  tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                  stroke="var(--border-subtle)"
                />
                <YAxis
                  domain={[0, 100]}
                  unit="%"
                  tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                  stroke="var(--border-subtle)"
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--surface-elevated)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: "12px",
                    color: "var(--text-primary)",
                    fontSize: "12px",
                  }}
                  labelStyle={{ color: "var(--text-secondary)" }}
                  formatter={(v) => (typeof v === "number" ? `${v.toFixed(1)}%` : String(v))}
                />
                <Legend
                  verticalAlign="top"
                  height={28}
                  iconType="plainline"
                  wrapperStyle={{ fontSize: 12, color: "var(--text-secondary)" }}
                />
                <Line
                  type="monotone"
                  dataKey="identification"
                  name="Identification"
                  stroke="var(--cta-bg)"
                  strokeWidth={2}
                  isAnimationActive={false}
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="exactOrMinor"
                  name="Exact + minor"
                  stroke="#3B82F6"
                  strokeWidth={2}
                  isAnimationActive={false}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <LiveHealth
        health={health}
        metric={healthMetric}
        onMetricChange={setHealthMetric}
        displayCheck={summary?.display_check}
      />

      {labelling && (
        <LabelStudio
          auditIds={labelling}
          relabel // finished frames labelled under an older rule: walked as given
          onClose={() => {
            setLabelling(null);
            setReloadKey((k) => k + 1); // the numbers follow what was saved
          }}
          onChanged={() => setReloadKey((k) => k + 1)}
          isAdmin={hasGroup("team_admin")}
        />
      )}
    </div>
  );
}
