// The CSV file of the Model page: the client's 12 KPIs with target and sample, then the numbers by product and by day.

import type { ApiModelPage, ApiModelSummary } from "./api-types";
import { dateRange, productName } from "./model-page.ts";
import { KPI_ORDER, kpiRows } from "./model-ui.ts";

type Cell = string | number | null | undefined;

const UNKNOWN = "not known";

/** One cell. A text that a spreadsheet would run as a formula gets a quote in front. */
export function csvCell(value: Cell): string {
  if (value === null || value === undefined) return UNKNOWN;
  let text = String(value);
  if (typeof value === "string" && /^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function kpiTable(summary: ApiModelSummary): Cell[][] {
  const rows = kpiRows(summary);
  // every one of the 12 has its row, also one the backend sent nothing for
  const all = KPI_ORDER.flatMap(({ name, label }) => {
    const mine = rows.filter((r) => r.key === name || (name === "minor_error_rate" && r.key === "exact_or_minor"));
    const unknown = (title: string): Cell[] => [title, null, "", null, null, ""];
    // the target of minor errors belongs to exact and minor together, so that row is there too
    if (mine.length === 0) return name === "minor_error_rate" ? [unknown(label), unknown("Exact + minor")] : [unknown(label)];
    return mine.map((r) => [r.label, r.value === "—" ? null : r.value, r.ci, r.target, r.sample, r.verdict]);
  });
  return [["kpi", "value", "likely_range_95", "target", "sample", "verdict"], ...all];
}

function productTable(page: ApiModelPage): Cell[][] {
  const names = page.sku_names;
  const rows = (page.products ?? []).map((p) => {
    const called = Object.entries(p.called);
    const said = page.trust?.said_0_but_it_was_there[p.sku];
    return [
      productName(p.sku, names),
      p.on_the_shelf_plan ? "yes" : "no",
      p.of,
      p.right,
      p.missed,
      called.reduce((n, [, units]) => n + units, 0),
      called.map(([sku, units]) => `${productName(sku, names)} ${units}`).join("; ") || "none",
      !page.trust ? null : said ? `${said[0]} of ${said[1]} ${said[1] === 1 ? "time" : "times"}` : "never said 0",
    ];
  });
  return [
    ["product", "on_the_shelf_plan", "units", "right", "missed", "called_something_else", "called_as", "said_0_but_it_was_there"],
    ...rows,
  ];
}

function dayTable(page: ApiModelPage): Cell[][] {
  // photos whose labellers were not sent: not known, not nobody
  const by = (d: ApiModelPage["days"][number], who: "person" | "agent") =>
    d.photos > 0 && Object.keys(d.labelled_by).length === 0 ? null : (d.labelled_by[who] ?? 0);
  const rows = page.days.map((d) => [
    d.day,
    d.version,
    d.state,
    d.of,
    d.right,
    d.missed,
    d.wrong_name,
    d.units_middle_hour,
    d.photos,
    d.too_hidden_to_name,
    by(d, "person"),
    by(d, "agent"),
  ]);
  return [
    ["day", "version", "state", "units", "right", "missed", "called_something_else", "units_per_photo", "photos",
      "too_hidden_to_name", "photos_labelled_by_people", "photos_labelled_by_an_agent"],
    ...rows,
  ];
}

export function modelCsv(page: ApiModelPage, summary: ApiModelSummary): string {
  const { from, to } = page.score ?? { from: null, to: null };
  const about: Cell[][] = [
    ["camera", page.camera_id],
    ["made_at", page.now],
    ["live_version", page.live_version],
    ["numbers_by_product_from_photos_of", from && to ? dateRange(from, to) : null],
    ["kpis_from_labelled_photos_of_the_live_version", summary.n_audits],
  ];
  return (
    "\uFEFF" +
    [about, kpiTable(summary), productTable(page), dayTable(page)]
      .map((table) => table.map((row) => row.map(csvCell).join(",")).join("\r\n"))
      .join("\r\n\r\n") +
    "\r\n"
  );
}

export const csvFileName = (page: Pick<ApiModelPage, "camera_id" | "now">): string =>
  `model-${(page.camera_id ?? "no-camera").replace(/[^\w-]+/g, "-")}-${page.now.slice(0, 10)}.csv`;
