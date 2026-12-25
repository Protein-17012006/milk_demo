// The sentences of "How this is measured": what the score is counted from and what it leaves out.

import type { ApiModelPage } from "./api-types";
import { dateRange } from "./model-page.ts";

const num = (n: number) => n.toLocaleString("en-US");
const some = (n: number, one: string, many: string) => `${num(n)} ${n === 1 ? one : many}`;

export function measuredText(page: Pick<ApiModelPage, "score" | "trust" | "days" | "live_version">): string[] {
  const { score, trust } = page;
  const out = ["A person or an AI agent names every unit in a photo, then the names are compared with what the model counted."];
  const scored = score && score.state !== "none" ? score : null;
  if (score && score.photos > 0) {
    const bare = score.photos - score.photos_with_goods;
    const when = score.from && score.to ? `, ${dateRange(score.from, score.to)}` : "";
    out.push(`${some(score.photos, "photo was", "photos were")} labelled${when}${bare ? `, ${num(bare)} of them with no goods` : ""}.`);
  }
  out.push(
    "The score is counted on the newest stretch of labelling, at most 14 days, in which one labeller did at least 85% of the photos: two people mark missed units differently."
  );
  const { from, to } = scored ?? { from: null, to: null };
  const unmarked =
    from && to
      ? page.days
          .filter((d) => d.version === page.live_version && d.day >= from && d.day <= to)
          .reduce((n, d) => n + d.photos_not_marked, 0)
      : 0;
  if (unmarked) {
    out.push(
      `${some(unmarked, "photo", "photos")} in which missed units were not marked ${unmarked === 1 ? "is" : "are"} left out of the count of missed units.`
    );
  }
  const hidden = scored?.too_hidden_to_name ?? 0;
  if (scored && hidden) {
    const one = hidden === 1;
    out.push(
      `${some(hidden, "more unit was", "more units were")} too hidden for anyone to name. ${one ? "It was" : "All were"} missed. ` +
        `Counting ${one ? "it" : "them"}, it is ${Math.round((scored.right * 100) / (scored.of + hidden))} of 100.`
    );
  }
  if (trust) {
    const left = trust.boxes_not_judged;
    out.push(`${some(left, "box", "boxes")} could not be judged and ${left === 1 ? "is" : "are"} left out.`);
  }
  if (scored?.likely_by_day) out.push("The likely range is worked out over days, not photos: photos of one day look alike.");
  return out;
}
