// Under the photo window's photo: the place being looked at, photo by photo through its day (3.8).

import React from "react";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import type { Shot } from "@/lib/model-places";

const RESULTS = {
  right: { words: "right", dot: "rounded-full bg-[var(--right-bar)]" },
  missed: { words: "missed", dot: "rounded-full border-2 border-[var(--mark)]" },
  wrong_name: { words: "called something else", dot: "bg-[var(--mark)]" },
  hidden: { words: "too hidden to name", dot: "rounded-full border border-[var(--text-muted)]" },
  absent: { words: "not there", dot: "!h-px bg-[var(--border-strong)]" },
};

export function PlaceStrip({ shots, current, onPick }: { shots: Shot[]; current: number; onPick: (shot: number) => void }) {
  return (
    <div role="group" aria-label="This place, photo by photo" data-model-strip className="mt-1.5 flex gap-0.5 overflow-x-auto">
      {shots.map(({ photo, mark }, i) => {
        const result = RESULTS[mark?.result ?? "absent"];
        const time = photo.taken_at.slice(11, 16);
        return (
          <button
            key={photo.id}
            type="button"
            aria-pressed={i === current}
            aria-label={`${time}: ${result.words}`}
            title={`${time}: ${result.words}`}
            onClick={() => onPick(i)}
            className={`flex h-10 min-w-6 flex-1 cursor-pointer flex-col items-center justify-center gap-1 rounded-md border text-note max-md:h-11 max-md:min-w-8 ${i === current ? "border-[var(--text-primary)] text-[var(--text-primary)]" : "border-transparent text-[var(--text-muted)]"} ${FOCUS_INSIDE}`}
          >
            <span aria-hidden="true" className={`block h-2.5 w-2.5 ${result.dot}`} />
            {Number(time.slice(0, 2))}
          </button>
        );
      })}
    </div>
  );
}
