"use client";

// Settings: how each store is set up (cameras, opening hours, shelf plan), one card per store; an administrator
// imports the catalogs here, and on a phone the account is here too.

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AccountPanel } from "@/components/layout/AccountPanel";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { createApiClient, type ApiStore } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useNow } from "@/lib/use-now";
import { useShelf, useShelfRenewal } from "@/lib/use-shelf";
import { ImportFiles } from "./ImportFiles";
import { StoreCard } from "./StoreCard";

export function SettingsView() {
  const { isApproved, hasGroup, getIdToken } = useAuth();
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const shelf = useShelf();
  const renewShelf = useShelfRenewal();
  const now = useNow();
  const [{ stores, failed }, setState] = useState<{ stores: ApiStore[] | null; failed: boolean }>({
    stores: null,
    failed: false,
  });
  const [editing, setEditing] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  const loadStores = useCallback(
    () =>
      api.getStores().then(
        (res) => setState({ stores: [...res.items].sort((a, b) => a.store_name.localeCompare(b.store_name)), failed: false }),
        () => setState((s) => ({ ...s, failed: true }))
      ),
    [api]
  );

  useEffect(() => {
    if (isApproved) void loadStores();
  }, [isApproved, loadStores]);

  const imported = () => {
    void loadStores();
    renewShelf();
    setVersion((n) => n + 1);
  };

  return (
    <Page title="Settings">
      {failed && <LoadFailed what="The stores" onRetry={() => void loadStores()} />}
      {!stores ? (
        !failed && (
          <Card aria-busy="true">
            <div className="space-y-2">
              <Skeleton className="h-[16px] w-[180px]" />
              <Skeleton className="h-[14px] w-[260px] max-w-full" />
              <Skeleton className="h-[14px] w-[220px]" />
            </div>
          </Card>
        )
      ) : stores.length === 0 ? (
        <Card>
          <p className="text-body text-[var(--text-muted)]">No stores to show.</p>
        </Card>
      ) : (
        stores.map((store) => (
          <StoreCard
            key={store.store_id}
            store={store}
            shelf={shelf}
            api={api}
            now={now}
            isAdmin={hasGroup("team_admin")}
            isTeam={hasGroup("team_admin", "field_team")}
            version={version}
            editing={editing === store.store_id}
            locked={editing !== null && editing !== store.store_id}
            onEdit={() => setEditing(store.store_id)}
            onClose={() => setEditing(null)}
          />
        ))
      )}
      {hasGroup("team_admin") && (
        <ImportFiles api={api} storeIds={(stores ?? []).map((s) => s.store_id)} onImported={imported} />
      )}
      <p data-timezone-note className="text-note text-[var(--text-muted)]">
        Every time on this site and in the CSV files is in Vietnam time (UTC+7).
      </p>
      <Card title="Account" className="md:hidden">
        <AccountPanel themeSwitch />
      </Card>
    </Page>
  );
}
