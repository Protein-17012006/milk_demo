"use client";

// Who is logged in and what they may do, with "Log out": the sidebar's account menu, and on a phone a card at the end
// of Settings, which also holds the light and dark switch the sidebar has in its foot.

import React from "react";
import { LogOut, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth";
import { roleName } from "@/lib/shell-ui";
import { useTheme } from "@/lib/theme-provider";

export function AccountPanel({ themeSwitch = false }: { themeSwitch?: boolean }) {
  const { user, signOut } = useAuth();
  const { isDark, toggle } = useTheme();

  if (!user) return <Skeleton className="h-[34px] w-full" />;
  return (
    <div className="space-y-3">
      <div className="min-w-0">
        <p className="break-all text-body font-medium text-[var(--text-primary)]">{user.email}</p>
        <p className="text-note text-[var(--text-secondary)]">{roleName(user.groups)}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {themeSwitch && (
          <Button size={32} icon={isDark ? Sun : Moon} onClick={toggle} data-theme-toggle>
            {isDark ? "Light mode" : "Dark mode"}
          </Button>
        )}
        <Button size={32} icon={LogOut} onClick={signOut}>
          Log out
        </Button>
      </div>
    </div>
  );
}
