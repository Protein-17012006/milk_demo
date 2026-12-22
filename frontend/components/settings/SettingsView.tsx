"use client";

// Settings: how each store is set up (cameras, opening hours, shelf plan), one card per store.

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { createApiClient, type ApiStore } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useNow } from "@/lib/use-now";
import { useShelf } from "@/lib/use-shelf";
import { StoreCard } from "./StoreCard";

export function SettingsView() {
  const { isApproved, hasGroup, getIdToken } = useAuth();
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const shelf = useShelf();
  const now = useNow();
  const [{ stores, failed }, setState] = useState<{ stores: ApiStore[] | null; failed: boolean }>({
    stores: null,
    failed: false,
  });
  const [editing, setEditing] = useState<string | null>(null);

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
            version={0}
            editing={editing === store.store_id}
            locked={editing !== null && editing !== store.store_id}
            onEdit={() => setEditing(store.store_id)}
            onClose={() => setEditing(null)}
          />
        ))
      )}
    </Page>
  );
}
