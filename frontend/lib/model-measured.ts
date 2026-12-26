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
  const { from, to } = scored ?? { from: null, to: null };
  // the days of the score; before there is one, every day of the version
  const unmarked = page.days
    .filter((d) => d.version === page.live_version && (!from || d.day >= from) && (!to || d.day <= to))
    .reduce((n, d) => n + d.photos_not_marked, 0);
  if (score && score.photos + unmarked > 0) {
    // score.photos have their missed units marked; those with goods are the ones that count
    const counted = score.photos_with_goods;
    const bare = score.photos - counted;
    const which = (n: number) => (scored ? num(n) : some(n, "labelled photo", "labelled photos"));
    const head =
      from && to
        ? `${some(score.photos + unmarked, "photo was", "photos were")} labelled, ${dateRange(from, to)}` +
          (bare || unmarked ? `, and ${num(counted)} of them ${counted === 1 ? "counts" : "count"}.` : ".")
        : `${some(counted, "photo counts", "photos count")} so far.`;
    out.push(
      head +
        (bare ? ` ${which(bare)} ${bare === 1 ? "shows" : "show"} no goods.` : "") +
        (unmarked ? ` In ${which(unmarked)} the missed units were not marked.` : "")
    );
  }
  out.push(windowRule(scored));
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
