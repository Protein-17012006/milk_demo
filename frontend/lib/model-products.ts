// The table "By product" of the Model page as text: one row for each product (spec 2026-12-25-model-page-design, 3.7).

import type { ApiModelPage, ApiModelProduct } from "./api-types";
import { productName, sampleOf, shortName } from "./model-page.ts";
import { dayText } from "./time.ts";

export interface ProductRow {
  sku: string;
  name: string;
  offPlan: boolean;
  /** Units of it on the shelf in the labelled photos. */
  units: string;
  /** share is null for a sample too small for a percent: text is then "48 of 62", or the days one by one. */
  right: { text: string; share: string | null };
  missed: number;
  called: { total: number; text: string };
  /** How often it was there when the model said 0. */
  zero: string;
}

const num = (n: number) => n.toLocaleString("en-US");

function rightText(p: ApiModelProduct, goneADay: boolean): ProductRow["right"] {
  // a day at 0 is hidden in a total: such a product is told day by day
  if (goneADay) {
    const days = Object.entries(p.by_day)
      .filter(([, [, of]]) => of > 0)
      .sort(([a], [b]) => a.localeCompare(b));
    return { text: days.map(([day, [right, of]]) => `${dayText(day)} ${num(right)} of ${num(of)}`).join(" · "), share: null };
  }
  if (sampleOf({ of: p.of, days: p.days }) !== "full") return { text: `${num(p.right)} of ${num(p.of)}`, share: null };
  return { text: num(p.right), share: `${Math.round((p.right / p.of) * 100)}%` };
}

/** null while the labelled photos are not enough to say anything of a product. */
export function productRows(page: Pick<ApiModelPage, "products" | "trust" | "sku_names" | "groups">): ProductRow[] | null {
  const { products, trust, sku_names: names, groups } = page;
  if (!products) return null;
  const all = products.map((p) => p.sku);
  const gone = new Set((groups ?? []).map((g) => g.key));
  return products.map((p) => {
    const called = Object.entries(p.called).sort(([, a], [, b]) => b - a);
    const said = trust?.said_0_but_it_was_there[p.sku];
    return {
      sku: p.sku,
      name: productName(p.sku, names),
      offPlan: !p.on_the_shelf_plan,
      units: num(p.of),
      right: rightText(p, gone.has(`all_day:${p.sku}`)),
      missed: p.missed,
      called: {
        total: called.reduce((n, [, units]) => n + units, 0),
        text: called.map(([sku, units]) => `${shortName(sku, names, all)} ${num(units)}`).join(", ") || "none",
      },
      zero: !trust ? "not known" : !said ? "never said 0" : `${num(said[0])} of ${num(said[1])} ${said[1] === 1 ? "time" : "times"}`,
    };
  });
}
