"use client";

// The live version, what it changed, the version before, the new one, and Put live, Discard, Roll back (3.6).

import React from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage, VersionAction } from "@/lib/api-types";
import { liveTitle } from "@/lib/model-page";
import { CandidateTable } from "./CandidateTable";

export interface VersionBlockProps {
  page: ApiModelPage;
  /** Only team_admin may act. */
  isAdmin: boolean;
  send: (body: { camera_id: string; action: VersionAction; version_id?: string }) => Promise<unknown>;
  /** Reads the page again after a request. */
  onSent: () => void;
}

const ACTIONS: [VersionAction, string][] = [["put_live", "Put live"], ["discard", "Discard"], ["rollback", "Roll back"]];

export function VersionBlock({ page, isAdmin }: VersionBlockProps) {
  return (
    <Card title={liveTitle(page.live_since)} data-model-versions>
      {page.candidate && <CandidateTable candidate={page.candidate} />}
      {isAdmin && (
        <div className="mt-3 flex flex-wrap gap-2">
          {ACTIONS.map(([action, words]) => (
            <Button key={action} size={32} data-model-action={action} disabled title={page.versions.actions[action] ?? undefined}>
              {words}
            </Button>
          ))}
        </div>
      )}
    </Card>
  );
}
