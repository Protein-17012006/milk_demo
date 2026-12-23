"use client";

// The Model page: is the camera sending, which version counts, how right it is on labelled frames, and the daily
// signs. Each part reads, fails and retries on its own.

import React, { useMemo, useState } from "react";
import { useAuth } from "@/lib/auth";
import { createApiClient } from "@/lib/api";
import { menuOptions, summaryQuery } from "@/lib/accuracy";
import { relabelQueue } from "@/lib/audit-labeling";
import { runStatus, storesStamp, type RunTone } from "@/lib/model-status";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { LabelStudio } from "@/components/label/LabelStudio";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { Accuracy } from "./Accuracy";
import { DailySigns } from "./DailySigns";
import { LabellerAgreement } from "./LabellerAgreement";
import { ModelVersions } from "./ModelVersions";

// green while photos arrive, amber when they stopped while they should not have
const DOT: Record<RunTone, string> = {
  running: "bg-[var(--success-text)]",
  quiet: "bg-[var(--text-muted)]",
  stopped: "bg-[var(--cta-bg)]",
  none: "bg-[var(--text-muted)]",
};
const HEALTH_DAYS = 14;

export function ModelView() {
  const { isLoading, isApproved, hasGroup, getIdToken } = useAuth();
  const allowed = isApproved && hasGroup("team_admin", "field_team");
  const isAdmin = hasGroup("team_admin");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const now = useNow();

  const [choice, setChoice] = useState("live");
  const [round, setRound] = useState(0); // bumped after a save in the labeller: every part reads again
  const [seen, setSeen] = useState<string[]>([]); // versions any summary has named
  const [labelling, setLabelling] = useState<string[] | null>(null);
  const [finding, setFinding] = useState(false);
  const [relabelFailed, setRelabelFailed] = useState(false);
  const stamp = String(round);

  const stores = useRead(allowed ? "stores" : null, storesStamp(round, now), () => api.getStores());
  const versions = useRead(allowed ? "versions" : null, stamp, () => api.getModelVersions());
  // one camera counts today; with more, the first one's live version is the one judged
  const live =
    versions.data || versions.failed
      ? (versions.data?.cameras.find((c) => c.state.live)?.state.live ?? null)
      : undefined;
  const query = allowed ? summaryQuery(choice, live) : null;
  // kept by what was asked, so the late answer of an earlier choice never lands under the new one
  const summary = useRead(query ? `${query.days}|${query.version ?? "all"}` : null, stamp, async () => {
    const data = await api.getModelSummary(query!.days, query!.version);
    setSeen((old) => [...new Set([...old, ...data.model_versions])]);
    return data;
  });
  const health = useRead(allowed ? "health" : null, stamp, () => api.getModelHealth(HEALTH_DAYS));

  if (isLoading) {
    return (
      <Page title="Model">
        <Skeleton className="h-[20px] w-[320px] max-w-full" />
        <Skeleton className="h-[96px] w-full" />
        <Skeleton className="h-[260px] w-full" />
      </Page>
    );
  }
  if (!allowed) {
    return (
      <Page title="Model">
        <p data-model-denied className="text-body text-[var(--text-secondary)]">
          The Model page is for the team that runs the model. Log in with a team account to label frames and see how
          the model scores.
        </p>
      </Page>
    );
  }

  const rows = stores.data?.items ?? [];
  const newest = rows.map((s) => s.last_capture_timestamp).filter((t): t is string => Boolean(t)).sort().at(-1) ?? null;

  const relabel = () => {
    setFinding(true);
    setRelabelFailed(false);
    api
      .listAudits("done", query?.days ?? 0, { oldRule: true })
      .then((res) => {
        const ids = relabelQueue(res.items);
        if (ids.length > 0) setLabelling(ids);
        else setRound((n) => n + 1); // relabelled meanwhile: read again, and the sentence goes
      })
      .catch(() => setRelabelFailed(true))
      .finally(() => setFinding(false));
  };

  const line = stores.failed && !stores.data ? (
    <LoadFailed what="The camera status" onRetry={stores.reload} busy={stores.busy} />
  ) : !stores.data ? (
    <Skeleton className="h-[18px] w-[320px] max-w-full" />
  ) : (
    rows.map((store) => {
      const status = runStatus(store, now);
      return (
        <p key={store.store_id} data-run-status data-tone={status.tone} className="flex items-start gap-2 text-body text-[var(--text-secondary)]">
          <span aria-hidden="true" className={`mt-[5px] h-2 w-2 shrink-0 rounded-full ${DOT[status.tone]}`} />
          <span>
            {rows.length > 1 ? `${store.store_id}: ` : ""}
            {status.text}
          </span>
        </p>
      );
    })
  );

  return (
    <Page title="Model" line={line}>
      <ModelVersions
        read={versions}
        send={api.requestModelVersion}
        isAdmin={isAdmin}
        names={summary.data?.sku_names ?? {}}
        lastPhoto={newest}
        now={now}
      />
      <Accuracy
        summary={summary}
        choice={query?.choice ?? choice}
        options={menuOptions(live, seen)}
        onChoice={setChoice}
        onRelabel={relabel}
        finding={finding}
        relabelFailed={relabelFailed}
      />
      <DailySigns health={health} now={now} />
      {isAdmin && <LabellerAgreement load={api.getLabellers} setKey={api.setAnswerKey} reloadKey={round} />}
      {labelling && (
        <LabelStudio
          auditIds={labelling}
          relabel // finished frames labelled under an older rule: walked as given
          onClose={() => {
            setLabelling(null);
            setRound((n) => n + 1); // the numbers follow what was saved
          }}
          onChanged={() => setRound((n) => n + 1)}
          isAdmin={isAdmin}
        />
      )}
    </Page>
  );
}
