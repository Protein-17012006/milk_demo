// The words of the Model page's first card under its three numbers, and the sentences of "What you can rely on".
// Spec 2026-12-25-model-page-design, 3.3 and 3.5.

import type { ApiLostGroup, ApiModelDay, ApiModelPage, ApiModelScore, ApiModelTrust, ApiVersionBefore } from "./api-types";
import { dateRange, earlyScoreText, oldScoreText, productName, shortName, type SkuNames } from "./model-page.ts";
import { dayText } from "./time.ts";

const count = (n: number): string => n.toLocaleString("en-US");

/** The lowest and highest "right of 100" among the days the score was counted on; null with fewer than two. */
export function singleDays(days: ApiModelDay[], score: ApiModelScore, live: string | null): [number, number] | null {
  const rights = days
    .filter((d) => d.state === "scored" && d.version === live && score.from !== null && score.to !== null && d.day >= score.from && d.day <= score.to)
    .flatMap((d) => (d.per_100 ? [d.per_100[0]] : []));
  return rights.length < 2 ? null : [Math.round(Math.min(...rights)), Math.round(Math.max(...rights))];
}

export function likelyText(score: ApiModelScore, days: ApiModelDay[], live: string | null): string | null {
  if (!score.likely_by_day) return null;
  const [low, high] = score.likely_by_day.map((v) => Math.round(v * 100));
  const single = singleDays(days, score, live);
  const range = single ? ` Single days: ${single[0]} to ${single[1]}.` : "";
  return `Likely between ${low} and ${high}.${range} The labels can be wrong too; this range does not include that.`;
}

const PEOPLE = ["", "a person", "two people"];

/** How many photos, of which days, labelled by whom. */
export function labelText(score: ApiModelScore): string {
  const { agent = 0, person = 0 } = score.labelled_by;
  const who = PEOPLE[score.people] || `${score.people} people`;
  const by: string[] = [];
  if (agent) by.push(`An AI agent labelled ${count(agent)}`);
  if (person) by.push(agent ? `${who} ${count(person)}` : `${who[0].toUpperCase()}${who.slice(1)} labelled ${count(person)}`);
  const dates = score.from && score.to ? `, ${dateRange(score.from, score.to)}` : "";
  const unchecked = agent ? " Nobody has rechecked the agent's labels yet." : "";
  return `${count(score.photos_with_goods)} photos${dates}. ${by.join(", ")}.${unchecked}`;
}

export function newerText(score: ApiModelScore): string | null {
  const newest = score.newest_labelled_photo?.slice(0, 10);
  return newest && score.to && newest > score.to ? `Newer labelled photos, up to ${dayText(newest)}, are not in this score yet.` : null;
}

/** What is said above the numbers of a score that is early or may not hold. */
export function scoreNote(score: ApiModelScore): string | null {
  if (score.state === "early") return earlyScoreText(score.days);
  return score.state === "old" && score.to ? oldScoreText(score.to) : null;
}

/** While the camera counts and no rule asks: that is not the same as right. */
export function quietText(page: Pick<ApiModelPage, "score" | "questions" | "display" | "days">, counting: boolean): string | null {
  const { score, display } = page;
  // a day that stood out is not quiet, whether or not a question is asked about it
  const fell = page.days?.some((d) => d.today && d.stood_out.some((s) => s.kind === "fell" || s.kind === "product_gone"));
  if (!counting || fell || page.questions.length > 0 || !score || score.state === "none" || !score.of_100 || !score.from || !score.to) return null;
  return (
    `Nothing unusual since ${display?.open_time ?? "06:00"} today. That does not mean right: on ${dateRange(score.from, score.to)} ` +
    `it missed ${score.of_100[1]} of 100, and nothing here would have shown it.`
  );
}

const ZONES: [key: string, words: string][] = [
  ["back", "in the back row"],
  ["lower", "on the lower shelf"],
  ["front", "in the front row"],
];

/** The units nobody could name, apart from the score, and the score with them in it. */
export function hiddenText(score: ApiModelScore, groups: ApiLostGroup[] | null): string | null {
  const hidden = score.too_hidden_to_name;
  if (!hidden) return null;
  const places = ZONES.flatMap(([key, words]) => {
    const n = groups?.find((g) => g.key === key)?.too_hidden_here ?? 0;
    return n ? [{ n, words }] : [];
  });
  // a group that lost nothing that can be named is not sent: then the places would not add up to the number
  const split = places.reduce((sum, p) => sum + p.n, 0) === hidden ? `: ${places.map((p) => `${count(p.n)} ${p.words}`).join(", ")}` : "";
  const one = hidden === 1;
  return (
    `${count(hidden)} more ${one ? "unit was" : "units were"} too hidden for anyone to name${split}. ` +
    `${one ? "It was" : "All were"} missed. Counting ${one ? "it" : "them"}, it is ${Math.round((score.right * 100) / (score.of + hidden))} of 100.`
  );
}

export interface VersionBeforeView {
  right: number;
  missed: number;
  wrong: number;
  dates: string;
  /** Its days end before the live version's first one, when no shelf line was drawn. */
  notSplit: boolean;
}

/** The score of the version before, shown in grey while the live one has none. */
export function versionBefore(before: ApiVersionBefore | null, liveSince: string | null): VersionBeforeView | null {
  if (!before?.of_100 || !before.from || !before.to || before.state === "none") return null;
  const [right, missed, wrong] = before.of_100;
  return { right, missed, wrong, dates: dateRange(before.from, before.to), notSplit: liveSince !== null && before.to < liveSince.slice(0, 10) };
}

export interface TrustLine {
  head: "The name." | "The count." | "Zero.";
  text: string;
}

const nameLine = ({ named_right: [right, of], weakest }: ApiModelTrust, names: SkuNames, skus: string[]): string | null => {
  if (!of) return null;
  const weak = weakest?.of
    ? ` Weakest: ${productName(weakest.sku, names)}. Of ${count(weakest.of)} units it called ${shortName(weakest.sku, names, skus)}, ${count(weakest.right)} were.`
    : "";
  return `When it counts a unit, the name is right ${count(right)} times of ${count(of)}.${weak}`;
};

const countLine = ({ counts_of_one_product_in_one_photo: { exact, low, high, all } }: ApiModelTrust): string | null => {
  if (!all) return null;
  const lean = low > high ? "More often low than high" : low < high ? "More often high than low" : "As often low as high";
  return `${lean}. Of ${count(all)} counts of one product in one photo: ${count(exact)} exact, ${count(low)} low, ${count(high)} high.`;
};

function zeroLine(trust: ApiModelTrust, names: SkuNames, skus: string[]): string | null {
  const said = Object.entries(trust.said_0_but_it_was_there).filter(([, [, of]]) => of > 0);
  if (said.length === 0) return null;
  const there = said.filter(([, [n]]) => n > 0);
  if (there.length === 0) {
    const times = said.reduce((sum, [, [, of]]) => sum + of, 0);
    return `It said 0 units ${count(times)} times for a product on the shelf plan, and the labels found none either.`;
  }
  const each = there.map(([sku, [n, of]], i) => {
    const name = shortName(sku, names, skus).replace(/^Slide /, "");
    return i === 0 ? `${name} was, ${count(n)} of ${count(of)} times` : `${name} ${count(n)} of ${count(of)}`;
  });
  return `When it says 0 units, the product may still be there: ${each.join("; ")}.`;
}

/** The name, the count and zero; a line without a sample is left out. */
export function trustLines(trust: ApiModelTrust, names: SkuNames): TrustLine[] {
  const skus = Object.keys(trust.said_0_but_it_was_there);
  const lines: [TrustLine["head"], string | null][] = [
    ["The name.", nameLine(trust, names, skus)],
    ["The count.", countLine(trust)],
    ["Zero.", zeroLine(trust, names, skus)],
  ];
  return lines.flatMap(([head, text]) => (text ? [{ head, text }] : []));
}
