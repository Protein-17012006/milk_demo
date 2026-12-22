// The pages of the menu, in order: the sidebar on a computer and the bar at the bottom of a phone read the same list.

import type React from "react";
import { Box, Gauge, Home, PieChart, Settings, Tag } from "lucide-react";
import type { CognitoGroup } from "@/lib/auth";

export interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  /** Only these groups see the item; none means everyone. */
  groups?: CognitoGroup[];
}

const TEAM: CognitoGroup[] = ["team_admin", "field_team"];

export const NAV_ITEMS: NavItem[] = [
  { href: "/home", label: "Home", icon: Home },
  { href: "/dashboard", label: "Dashboard", icon: PieChart },
  { href: "/category", label: "Category", icon: Box },
  { href: "/model", label: "Model", icon: Gauge, groups: TEAM },
  { href: "/label", label: "Label", icon: Tag, groups: TEAM },
  { href: "/settings", label: "Settings", icon: Settings },
];
