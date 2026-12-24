"use client";

// Who is logged in and what they may do, with "Log out": the sidebar's account menu, and on a phone a card at the end
// of Settings, which also holds the light and dark switch the sidebar has in its foot.

import React, { useId } from "react";
import { LogOut } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { WallSwitch } from "@/components/ui/WallSwitch";
import { useAuth } from "@/lib/auth";
import { roleName } from "@/lib/shell-ui";

export function AccountPanel({ themeSwitch = false }: { themeSwitch?: boolean }) {
  const switchId = useId();
  const { user, signOut } = useAuth();

  if (!user) return <Skeleton className="h-[34px] w-full" />;
  return (
    <div className="space-y-3">
      <div className="min-w-0">
        <p className="break-all text-body font-medium text-[var(--text-primary)]">{user.email}</p>
        <p className="text-note text-[var(--text-secondary)]">{roleName(user.groups)}</p>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {themeSwitch && (
          <span className="-ml-[9px] flex items-center">
            <WallSwitch id={switchId} />
            <label htmlFor={switchId} className="flex min-h-10 cursor-pointer items-center pl-0.5 text-body text-[var(--text-primary)]">
              Light or dark
            </label>
          </span>
        )}
        <Button icon={LogOut} onClick={signOut}>
          Log out
        </Button>
      </div>
    </div>
  );
}
