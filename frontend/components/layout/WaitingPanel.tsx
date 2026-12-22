"use client";

// What an account that is not approved yet sees in place of every page. It reads the sign-in token anew, so an account
// approved a moment ago does not wait up to an hour for the old token to run out.

import React, { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Page } from "@/components/ui/Page";
import { useAuth } from "@/lib/auth";

export function WaitingPanel() {
  const { user, getIdToken, signOut } = useAuth();
  const [checking, setChecking] = useState(false);
  const [said, setSaid] = useState<string | null>(null);
  const asked = useRef(false);

  // Approval shows in the new token: the frame then takes this panel away by itself.
  useEffect(() => {
    if (asked.current) return;
    asked.current = true;
    void getIdToken(true);
  }, [getIdToken]);

  const check = async () => {
    setChecking(true);
    setSaid(null);
    const token = await getIdToken(true);
    setChecking(false);
    setSaid(token ? "Not approved yet." : "Could not check. Try again.");
  };

  return (
    <Page title="Waiting for approval">
      <Card data-waiting-banner>
        <p className="break-words text-body text-[var(--text-secondary)]">
          You are logged in as <strong className="font-medium text-[var(--text-primary)]">{user?.email}</strong>. An
          administrator has to approve this account before it shows shelf data.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Button busy={checking} onClick={() => void check()}>
            Check again
          </Button>
          <Button kind="quiet" onClick={signOut}>
            Log out
          </Button>
          {said && (
            <p role="status" className="text-body text-[var(--text-secondary)]">
              {said}
            </p>
          )}
        </div>
      </Card>
    </Page>
  );
}
