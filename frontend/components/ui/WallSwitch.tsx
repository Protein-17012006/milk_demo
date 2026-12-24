"use client";

// The light and dark switch: the wall switch of the landing page, with its colours. Down is day.

import React from "react";
import { useTheme } from "@/lib/theme-provider";

export function WallSwitch({ id }: { id?: string }) {
  const { isDark, toggle } = useTheme();
  const label = isDark ? "Switch to light mode" : "Switch to dark mode";
  return (
    // 44 x 48 for a finger; the outline of the keyboard is that of the plate
    <button type="button" id={id} data-theme-toggle aria-label={label} title={label} onClick={toggle} className="group grid h-12 w-11 shrink-0 cursor-pointer place-items-center outline-none">
      <span className="block h-10 w-[26px] rounded-[6px] bg-[#f6f9f8] p-[3px] shadow-[0_0_0_1px_var(--field),0_2px_3px_#0a192329] group-focus-visible:outline-2 group-focus-visible:outline-offset-4 group-focus-visible:outline-[var(--focus)] dark:bg-[#223350]">
        <span className="relative block h-full rounded-[3.5px] bg-[linear-gradient(#cfd8d5_0_50%,#ffffff_50%_100%)] shadow-[inset_0_1px_2px_#0a192347] after:absolute after:bottom-[5px] after:left-1/2 after:-ml-[3px] after:h-[1.5px] after:w-1.5 after:bg-[#97a4a2] dark:rotate-180 dark:bg-[linear-gradient(#111c30_0_50%,#4c628a_50%_100%)] dark:after:bg-[#93a6c4]" />
      </span>
    </button>
  );
}
