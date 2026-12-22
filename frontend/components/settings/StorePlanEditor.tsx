"use client";

// The editor of a store's opening hours and shelf plan, inside its card. The three groups follow the saved plan, so
// a product does not jump away while it is being ticked.

import React, { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { ApiError, type ApiShelfPlan, type createApiClient } from "@/lib/api";
import { hoursProblem, notImported, notSeenTicked, planError, planGroups, planLines, planMatches, planToSave, type PlanProduct } from "@/lib/shelf-plan-ui";

interface EditorProps {
  storeId: string;
  plan: ApiShelfPlan;
  products: PlanProduct[];
  api: ReturnType<typeof createApiClient>;
  onSaved: (plan: ApiShelfPlan) => void;
  onCancel: () => void;
}

const LEGEND = "mb-1 text-body font-medium text-[var(--text-primary)]";

export function StorePlanEditor({ storeId, plan, products, api, onSaved, onCancel }: EditorProps) {
  const [openTime, setOpenTime] = useState(plan.open_time ?? "");
  const [closeTime, setCloseTime] = useState(plan.close_time ?? "");
  // the plan as it was when the editor opened: an import can read it again while the ticks are being changed
  const [opened] = useState(() => ({ skus: plan.expected_skus, source: plan.source }));
  const [ticked, setTicked] = useState(() => new Set(opened.skus));
  const [query, setQuery] = useState("");
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const groups = useMemo(() => planGroups(products, plan), [products, plan]);
  const locked = useMemo(() => notImported(groups), [groups]);
  const savedPlan = plan.source === "saved";
  const names = new Map(products.map((p) => [p.sku_id, p.sku_name]));
  const notSeen = notSeenTicked(
    ticked,
    savedPlan ? plan.expected_skus : [],
    plan.suggested.map((s) => s.sku_id)
  )
    .map((sku) => ({ sku, name: names.get(sku) ?? sku }))
    .sort((a, b) => a.name.localeCompare(b.name));
  const found = groups.other.filter((p) => planMatches(p.sku_name, query));

  const toggle = (sku: string) =>
    setTicked((prev) => {
      const next = new Set(prev);
      if (!next.delete(sku)) next.add(sku);
      return next;
    });
  const boxes = (list: PlanProduct[]) =>
    list.map((p) => (
      <label
        key={p.sku_id}
        className={`flex min-h-8 items-center gap-2 py-1 text-body max-md:min-h-10 ${locked.has(p.sku_id) ? "" : "cursor-pointer"}`}
      >
        <input
          type="checkbox"
          data-sku={p.sku_id}
          checked={ticked.has(p.sku_id)}
          disabled={locked.has(p.sku_id)}
          onChange={() => toggle(p.sku_id)}
          className="h-4 w-4 shrink-0 accent-[var(--cta-bg)]"
        />
        <span className="min-w-0 break-words">
          {p.sku_name}
          {locked.has(p.sku_id) && (
            <span className="block text-note text-[var(--text-muted)]">Import it in the product list first.</span>
          )}
        </span>
      </label>
    ));

  const save = async () => {
    const { body, problem: unticked } = planToSave(ticked, opened, locked);
    const refused = hoursProblem(openTime, closeTime) ?? unticked;
    setProblem(refused);
    if (refused) return;
    setSaving(true);
    try {
      onSaved(await api.saveShelfPlan(storeId, { open_time: openTime, close_time: closeTime, ...body }));
    } catch (err) {
      setProblem(err instanceof ApiError ? planError(err.code, err.message) : "Could not save the shelf plan.");
      setSaving(false);
    }
  };

  return (
    // the whole editor is locked while saving: a tick made then would be lost
    <fieldset disabled={saving} className="min-w-0 space-y-4">
      <div className="flex flex-wrap gap-3">
        <TextField label="Opens" type="time" value={openTime} onChange={(e) => setOpenTime(e.target.value)} className="w-[140px]" />
        <TextField label="Closes" type="time" value={closeTime} onChange={(e) => setCloseTime(e.target.value)} className="w-[140px]" />
      </div>

      {plan.source === "suggested" && (
        <p className="text-body text-[var(--text-secondary)]">
          This store uses the automatic list. It stays automatic until you tick or untick a product.
        </p>
      )}
      <fieldset>
        <legend className={LEGEND}>On the plan ({groups.onPlan.length})</legend>
        {boxes(groups.onPlan)}
      </fieldset>
      <fieldset>
        <legend className={LEGEND}>Seen on the shelf, not on the plan ({groups.seen.length})</legend>
        {boxes(groups.seen)}
      </fieldset>
      <details>
        <summary className={`${LEGEND} cursor-pointer py-1 max-md:py-2.5`}>Other products ({groups.other.length})</summary>
        <div className="space-y-3">
          {groups.other.length > 12 && (
            <TextField
              label="Search products"
              hideLabel
              placeholder="Search products"
              type="search"
              icon={Search}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="max-w-[320px]"
            />
          )}
          {planLines(found).map((line) => (
            <fieldset key={line.label}>
              <legend className="text-note font-medium text-[var(--text-secondary)]">{line.label}</legend>
              {boxes(line.products)}
            </fieldset>
          ))}
          {query && found.length === 0 && <p className="text-body text-[var(--text-muted)]">No product matches.</p>}
        </div>
      </details>

      {notSeen.length > 0 && (
        <Notice tone="attention" data-not-seen-warning>
          {notSeen.map((p) => (
            <p key={p.sku}>
              {p.name} was not seen in the last 7 days. It will read Out of stock until the camera sees it.
            </p>
          ))}
        </Notice>
      )}
      {problem && <Notice tone="problem">{problem}</Notice>}
      <p className="text-body text-[var(--text-secondary)]">
        Saving works out the last 15 days again; it takes a few minutes.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button kind="main" busy={saving} onClick={() => void save()}>
          Save shelf plan
        </Button>
        <Button kind="quiet" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </fieldset>
  );
}
