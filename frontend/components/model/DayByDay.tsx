"use client";

// "Day by day": one row for each day and version, newest first; a press opens the day under its row (3.4).

import React, { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage } from "@/lib/api-types";
import { dayText } from "@/lib/time";
import { DayDetails } from "./DayDetails";
import { NoData } from "./NoData";

const ROWS = 9;

export function DayByDay({ page }: { page: ApiModelPage }) {
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const rows = all ? page.days : page.days.slice(0, ROWS);
  return (
    <Card
      title="Day by day"
      action={
        page.days.length > ROWS && (
          <Button size={32} data-model-earlier aria-expanded={all} onClick={() => setAll(!all)}>
            Earlier days
          </Button>
        )
      }
    >
      {rows.length === 0 && <NoData>No day to show yet.</NoData>}
      <ul>
        {rows.map((day) => {
          const key = `${day.day} ${day.version}`;
          return (
            <li key={key} data-model-day={day.day} data-version={day.version} className="text-body">
              <Button kind="words" data-model-day-toggle aria-expanded={open === key} onClick={() => setOpen(open === key ? null : key)}>
                {dayText(day.day)}
              </Button>
              {open === key && <DayDetails day={day} page={page} />}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
