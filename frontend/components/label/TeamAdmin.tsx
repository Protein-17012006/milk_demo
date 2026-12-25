"use client";

// The team admin's part of the Label page, under the two pieces of work: "Relabel" for frames labelled under an older
// rule, and Labeller agreement with the answer keys. Not mounted for anyone else, so nothing is read for them.

import React, { useLayoutEffect, useRef, useState } from "react";
import type { createApiClient } from "@/lib/api";
import { relabelQueue } from "@/lib/audit-labeling";
import { oldRuleText } from "@/lib/label-admin";
import { useRead } from "@/lib/use-read";
import { Button } from "@/components/ui/Button";
import { Card, focusHeading } from "@/components/ui/Card";
import { LoadFailed, Notice } from "@/components/ui/Notice";
import { LabellerAgreement } from "./LabellerAgreement";

interface TeamAdminProps {
  api: ReturnType<typeof createApiClient>;
  /** Bumped by the page after a save in the labeller. */
  reloadKey: number;
  /** The page is between two reads or the studio is open: nothing starts. */
  waiting: boolean;
  /** Opens the studio on finished frames; with none left the page only reads again. */
  onRelabel: (ids: string[]) => void;
}

function OldRule({ text, waiting, find }: { text: string; waiting: boolean; find: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const card = useRef<HTMLDivElement>(null);

  // the last relabelled frame takes this card away; the keyboard must not be left with nothing
  useLayoutEffect(() => {
    const node = card.current;
    return () => {
      if (!node?.contains(document.activeElement)) return;
      const start = document.querySelector<HTMLElement>('[data-start="all"]');
      const heading = document.querySelector<HTMLElement>("[data-frames-card] h2");
      if (start) start.focus();
      else if (heading) focusHeading(heading);
    };
  }, []);

  const press = async () => {
    if (busy || waiting) return;
    setBusy(true);
    setFailed(false);
    try {
      await find();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={card}>
      <Card title="Frames under the old rule" note={text} data-old-rule>
        <div className="space-y-2.5">
          {/* aria-disabled, not disabled: the button keeps the keyboard while it looks and while the page reads again */}
          <Button
            size={32}
            className="max-md:hidden aria-disabled:opacity-50"
            aria-disabled={busy || waiting || undefined}
            aria-busy={busy || undefined}
            onClick={() => void press()}
            data-relabel-old-frames
          >
            Relabel
          </Button>
          <p className="text-body text-[var(--text-muted)] md:hidden">Labelling needs a computer screen.</p>
          {failed && <Notice tone="problem">The frames to relabel could not be loaded.</Notice>}
        </div>
      </Card>
    </div>
  );
}

export function TeamAdmin({ api, reloadKey, waiting, onRelabel }: TeamAdminProps) {
  // the summary of everything labelled: only for the count of frames under the old rule
  const summary = useRead("label-old-rule", `${reloadKey}`, () => api.getModelSummary(0));
  const text = oldRuleText(summary.data?.old_rule_frames);
  const find = async () => {
    const res = await api.listAudits("done", 0, { oldRule: true });
    const ids = relabelQueue(res.items);
    onRelabel(ids);
    if (ids.length === 0) summary.reload(); // relabelled meanwhile: the sentence goes
  };

  return (
    <>
      {summary.failed && !summary.data && (
        <LoadFailed what="The count of frames under the old rule" onRetry={summary.reload} busy={summary.busy} />
      )}
      {text && <OldRule text={text} waiting={waiting} find={find} />}
      {/* read after the summary: the account runs few Lambdas at once */}
      {(summary.data || summary.failed) && (
        <LabellerAgreement load={api.getLabellers} setKey={api.setAnswerKey} reloadKey={reloadKey} />
      )}
    </>
  );
}
