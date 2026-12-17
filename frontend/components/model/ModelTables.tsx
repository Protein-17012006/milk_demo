"use client";

import { type ApiCheckLevel, type ApiModelSummary, type ApiPerSkuRow, type ApiPeriod, type DayPeriod } from "@/lib/api";
import {
  PERIODS,
  PERIOD_NOTE,
  PRESENCE,
  PRESENCE_INFO,
  cellText,
  checkLevelText,
  ciText,
  notEnoughText,
  periodCellText,
  plural,
  statParts,
  statText,
} from "@/lib/model-ui";
import { BADGE_COLORS, badgeLabel, reliabilityText } from "@/lib/reliability-ui";

export const CARD = "rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)]";

type NameOf = (label: string) => string;

const NUM_HEAD = "py-2 pl-3 text-right font-medium";
const NUM = "py-2 pl-3 text-right tabular-nums";

/** A number with its 95% interval in small type under it. */
export function ValueCell({ text, ci }: { text: string; ci: string }) {
  return (
    <td className={NUM}>
      {text}
      {ci && <span className="block text-[11px] leading-tight text-[var(--text-muted)]">{ci}</span>}
    </td>
  );
}

/** Each SKU both ways, with its bias per frame; a SKU below the sample rule shows why instead of its numbers. On a
 * phone the table scrolls sideways rather than squeezing its columns together. */
export function PerSkuTable({ rows, nameOf }: { rows: ApiPerSkuRow[]; nameOf: NameOf }) {
  return (
    <div className="overflow-x-auto">
      <table data-per-sku className="w-full min-w-[760px] text-left text-[13px] text-[var(--text-primary)]">
        <thead className="border-b border-[var(--border-subtle)] text-[11.5px] text-[var(--text-muted)]">
          <tr>
            <th className="py-2 pr-2 font-medium">SKU</th>
            <th className={NUM_HEAD}>Model</th>
            <th className={NUM_HEAD}>Truth</th>
            <th className={NUM_HEAD}>Named right</th>
            <th className={NUM_HEAD}>Found right</th>
            <th className={NUM_HEAD}>Bias / frame</th>
            <th className={NUM_HEAD}>Missed</th>
            <th className="py-2 pl-3 font-medium">Mostly mistaken for</th>
            <th className="py-2 pl-3 font-medium">Reliability</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)]">
          {rows.map((r) => (
            <tr key={r.sku_id} className="align-top transition-colors hover:bg-[var(--surface-subtle)]">
              <td className="py-2 pr-2 font-medium text-[var(--text-primary)]">{nameOf(r.sku_id)}</td>
              <td className={NUM}>{r.model_units}</td>
              <td className={NUM}>{r.true_units}</td>
              {r.enough === false ? (
                <td data-not-enough colSpan={3} className={`${NUM} text-[12px] text-[var(--text-muted)]`}>
                  {notEnoughText(r)}
                </td>
              ) : (
                <>
                  <ValueCell
                    text={cellText(r.id_accuracy, "percent", r.model_units, "box", "boxes")}
                    ci={ciText(r.id_accuracy_ci)}
                  />
                  <ValueCell text={cellText(r.found_right, "percent", r.true_units, "can")} ci={ciText(r.found_right_ci)} />
                  {/* a row's SKU was counted in some frame, so its bias has a frame; 0 only if that ever fails */}
                  <ValueCell
                    text={cellText(r.bias_per_frame, "signed", 0, "frame")}
                    ci={ciText(r.bias_per_frame_ci, "signed")}
                  />
                </>
              )}
              <td className={NUM}>{r.missed_units}</td>
              <td className="py-2 pl-3 text-[var(--danger-text)]">
                {r.confused_as ? `${nameOf(r.confused_as)} (${r.confused_count})` : ""}
              </td>
              <td className="py-2 pl-3">
                {r.badge && (
                  <span
                    data-reliability={r.badge}
                    title={reliabilityText({
                      badge: r.badge,
                      named_right: r.id_accuracy,
                      found_right: r.found_right ?? null,
                      true_units: r.true_units,
                      frames: r.frames ?? 0,
                      confused_as: null,
                    })}
                    className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium ${BADGE_COLORS[r.badge]}`}
                  >
                    {badgeLabel(r.badge)}
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The three present-or-absent shares, what they mean, and the same question asked of the Dashboard's checks. */
export function PresenceCard({
  presence,
  checkLevel,
}: {
  presence: NonNullable<ApiModelSummary["presence"]>;
  checkLevel?: ApiCheckLevel;
}) {
  return (
    <section data-presence className={`${CARD} p-5`}>
      <h2 className="mb-3 text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">Present or absent</h2>
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        {PRESENCE.map(({ key, label, hint }) => {
          const { text, detail } = statParts(presence[key], "percent", "SKU row");
          return (
            <div
              key={key}
              data-presence-stat={key}
              title={hint}
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3.5 py-3"
            >
              <p className="text-[12px] font-medium text-[var(--text-secondary)]">{label}</p>
              <p
                className={`mt-1 font-semibold leading-tight tabular-nums text-[var(--text-primary)] ${presence[key].value === null ? "text-[13px]" : "text-[20px] tracking-[-0.02em]"}`}
              >
                {text}
              </p>
              <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">{detail}</p>
            </div>
          );
        })}
      </div>
      <p className="mt-3 text-[12.5px] leading-[1.55] text-[var(--text-secondary)]">
        <span className="font-medium text-[var(--text-primary)]">What it measures. </span>
        {PRESENCE_INFO.what}
      </p>
      <p className="mt-1 text-[12.5px] leading-[1.55] text-[var(--text-secondary)]">
        <span className="font-medium text-[var(--text-primary)]">How to read it. </span>
        {PRESENCE_INFO.read}
      </p>
      {checkLevel && (
        <p data-check-level className="mt-3 border-t border-[var(--border-subtle)] pt-3 text-[12.5px] text-[var(--text-primary)]">
          {checkLevelText(checkLevel)}
        </p>
      )}
    </section>
  );
}

/** Identification and present-or-absent per time of day, then each SKU both ways. */
export function PeriodCard({
  periods,
  skus,
  nameOf,
}: {
  periods: Record<DayPeriod, ApiPeriod>;
  skus: string[];
  nameOf: NameOf;
}) {
  return (
    <section data-by-period className={`${CARD} p-5`}>
      <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">By time of day</h2>
      <p className="mb-3 mt-1 text-[12px] text-[var(--text-muted)]">{PERIOD_NOTE}</p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-[12.5px] text-[var(--text-primary)]">
          <thead className="border-b border-[var(--border-subtle)] text-[11.5px] text-[var(--text-muted)]">
            <tr>
              <th className="py-2 pr-3 font-medium">SKU</th>
              {PERIODS.map((p) => (
                <th key={p.key} className="px-2 py-2 font-medium">
                  <span className="block text-[12.5px] font-medium text-[var(--text-primary)]">{p.label}</span>
                  {p.hours} · {plural(periods[p.key].frames, "frame")}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]">
            <tr className="transition-colors hover:bg-[var(--surface-subtle)]">
              <th className="py-2 pr-3 font-medium text-[var(--text-primary)]">Identification, all SKUs</th>
              {PERIODS.map((p) => (
                <td key={p.key} className="px-2 py-2 text-[var(--text-secondary)]">
                  {statText(periods[p.key].overall_identification_accuracy, "percent", "box", "boxes")}
                </td>
              ))}
            </tr>
            <tr className="transition-colors hover:bg-[var(--surface-subtle)]">
              <th className="py-2 pr-3 font-medium text-[var(--text-primary)]">Present or absent agree</th>
              {PERIODS.map((p) => (
                <td key={p.key} className="px-2 py-2 text-[var(--text-secondary)]">
                  {statText(periods[p.key].presence_agree, "percent", "SKU row")}
                </td>
              ))}
            </tr>
            {skus.map((sku) => (
              <tr key={sku} className="transition-colors hover:bg-[var(--surface-subtle)]">
                <td className="py-2 pr-3 font-medium text-[var(--text-primary)]">{nameOf(sku)}</td>
                {PERIODS.map((p) => (
                  <td key={p.key} className="px-2 py-2 text-[var(--text-secondary)]">
                    {periodCellText(periods[p.key].per_sku[sku])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
