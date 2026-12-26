// The sentences of "How this is measured": what the score is counted from and what it leaves out.

import type { ApiModelPage } from "./api-types";
import { dateRange } from "./model-page.ts";

const num = (n: number) => n.toLocaleString("en-US");
const some = (n: number, one: string, many: string) => `${num(n)} ${n === 1 ? one : many}`;

const STRETCH = "The score is counted on the newest stretch of labelling, at most 14 days";

/** Which days the score is counted on. That one labeller did most of them is said only when the labels show it: the
 * backend takes all labellers together when nobody has enough (spec 4.2). */
function windowRule(score: ApiModelPage["score"]): string {
  if (!score) return `${STRETCH}.`;
  const { agent = 0, person = 0 } = score.labelled_by;
  const all = agent + person;
  const most = (n: number) => all > 0 && n * 100 >= all * 85;
  if (most(agent) || (score.people === 1 && most(person))) {
    return `${STRETCH}, in which one labeller did at least 85% of the photos: two people mark missed units differently.`;
  }
  // how much each of several people did is not sent
  if (score.people > 1 && most(person)) return `${STRETCH}.`;
  return "The score is counted on the newest labelled days, at most 14. No one labeller did 85% of these photos, so their work is counted together.";
}

export function measuredText(page: Pick<ApiModelPage, "score" | "trust" | "days" | "live_version">): string[] {
  const { score, trust } = page;
  const out = ["A person or an AI agent names every unit in a photo, then the names are compared with what the model counted."];
  const scored = score && score.state !== "none" ? score : null;
  const { from, to } = score ?? { from: null, to: null };
  const unmarked =
    from && to
      ? page.days
          .filter((d) => d.version === page.live_version && d.day >= from && d.day <= to)
          .reduce((n, d) => n + d.photos_not_marked, 0)
      : 0;
  // score.photos are those that count: the ones without marks are labelled too
  const labelled = score ? score.photos + unmarked : 0;
  if (score && labelled > 0) {
    const bare = score.photos - score.photos_with_goods;
    const when = score.from && score.to ? `, ${dateRange(score.from, score.to)}` : "";
    out.push(`${some(labelled, "photo was", "photos were")} labelled${when}${bare ? `, ${num(bare)} of them with no goods` : ""}.`);
  }
  out.push(windowRule(scored));
  if (unmarked) {
    const one = unmarked === 1;
    out.push(`${num(unmarked)} of the ${num(labelled)} photos ${one ? "does" : "do"} not count: ${one ? "its" : "their"} missed units were not marked.`);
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
