export const categories = [
  { key: "field_goal_pct", label: "FG%", rate: true },
  { key: "free_throw_pct", label: "FT%", rate: true },
  { key: "three_point_field_goals_made", label: "3PM", rate: false },
  { key: "points", label: "PTS", rate: false },
  { key: "rebounds", label: "REB", rate: false },
  { key: "assists", label: "AST", rate: false },
  { key: "steals", label: "STL", rate: false },
  { key: "blocks", label: "BLK", rate: false },
  { key: "turnovers", label: "TO", rate: false },
] as const;

export type Stat = (typeof categories)[number]["key"];
type Category = (typeof categories)[number];
export type Inputs = Partial<Record<Stat | `${Stat}_attempts`, string>>;
type Result = "win" | "loss" | "tie" | "unknown";
export type ScoreMode = "categories" | "one_win";

export interface YahooObservation {
  week: number;
  observed_at: string;
  category_results: Partial<Record<Stat, Exclude<Result, "unknown">>>;
  final_result: Exclude<Result, "unknown"> | null;
  reported_rates: [
    Partial<Record<Stat, number>>,
    Partial<Record<Stat, number>>,
  ];
}

export interface Production {
  value: number | null;
  attempts: number | null;
}

interface RateChange {
  stat?: string | null;
  added_rate?: Production | null;
  dropped_rate?: Production | null;
}

export interface Pickup {
  asset_id: string;
  name: string;
  availability: "available" | "waivers" | "manual";
  categories: RateChange[];
}

export interface WaiverScenario {
  targetCategories?: string[];
  pickup: Pickup;
  dropId: string;
  dropName: string;
  offset: number;
  from: string;
  through: string;
}

export interface Starts {
  added: string;
  dropped: string;
  verified: boolean;
  effectiveOn?: string;
}

export interface Matchup {
  label: string;
  start: string;
  end: string;
  score: [Inputs, Inputs];
  remaining: [Inputs, Inputs];
  starts: Record<string, Starts>;
  yahooOpponentId?: string | null;
  yahoo?: YahooObservation;
}

export const emptyStarts: Starts = { added: "", dropped: "", verified: false };

export function newMatchup(label: string): Matchup {
  return {
    label,
    start: "",
    end: "",
    score: [{}, {}],
    remaining: [{}, {}],
    starts: {},
  };
}

export function zeroTotals(): Inputs {
  const totals: Inputs = {};
  for (const category of categories) {
    totals[category.key] = "0";
    if (category.rate) totals[`${category.key}_attempts`] = "0";
  }
  return totals;
}

function nonnegative(input?: string) {
  if (!input?.trim()) return null;
  const value = Number(input);
  return Number.isFinite(value) && value >= 0 ? value : null;
}

function readTotals(input: Inputs, category: Category): Production | null {
  const value = nonnegative(input[category.key]);
  if (value === null) return null;
  if (!category.rate) return { value, attempts: null };
  const attempts = nonnegative(input[`${category.key}_attempts`]);
  return attempts !== null && value <= attempts ? { value, attempts } : null;
}

export function manualPickup(name: string, rates: [Inputs, Inputs]): Pickup {
  return {
    asset_id: "manual",
    name: name || "Manual add/drop",
    availability: "manual",
    categories: categories.map((category) => ({
      stat: category.key,
      added_rate: readTotals(rates[0], category),
      dropped_rate: readTotals(rates[1], category),
    })),
  };
}

const playableStarts = (input: string) => {
  const parsed = nonnegative(input);
  return parsed !== null && Number.isInteger(parsed) ? parsed : null;
};

function project(
  current: Production | null,
  remaining: Production | null,
  category: Category,
) {
  if (!current || !remaining) return null;
  return {
    value: (current.value ?? 0) + (remaining.value ?? 0),
    attempts: category.rate
      ? (current.attempts ?? 0) + (remaining.attempts ?? 0)
      : null,
  };
}

function rate(totals: Production | null, category: Category) {
  if (!totals) return null;
  if (!category.rate) return totals.value;
  return totals.attempts ? (100 * (totals.value ?? 0)) / totals.attempts : null;
}

function outcome(
  mine: number | null,
  theirs: number | null,
  category: Category,
): Result {
  if (mine === null || theirs === null) return "unknown";
  const margin = category.key === "turnovers" ? theirs - mine : mine - theirs;
  return Math.abs(margin) < 1e-9 ? "tie" : margin > 0 ? "win" : "loss";
}

function contribution(
  sample: Production | null | undefined,
  starts: number,
  pct: boolean,
) {
  if (!starts) return { value: 0, attempts: 0 };
  if (sample?.value == null || (pct && sample.attempts === null)) return null;
  return {
    value: sample.value * starts,
    attempts: (sample.attempts ?? 0) * starts,
  };
}

function replace(
  remaining: Production | null,
  change: RateChange | undefined,
  category: Category,
  addStarts: number | null,
  dropStarts: number | null,
): Production | null {
  if (!remaining || addStarts === null || dropStarts === null) return null;
  const add = contribution(change?.added_rate, addStarts, category.rate);
  const drop = contribution(change?.dropped_rate, dropStarts, category.rate);
  if (!add || !drop) return null;
  const value = (remaining.value ?? 0) - drop.value;
  const attempts = (remaining.attempts ?? 0) - drop.attempts;
  if (
    value < -1e-9 ||
    (category.rate && (attempts < -1e-9 || value > attempts + 1e-9))
  ) {
    return null;
  }
  return {
    value: Math.max(0, value) + add.value,
    attempts: category.rate ? Math.max(0, attempts) + add.attempts : null,
  };
}

export function confirmedStarts(matchup: Matchup, pickup: Pickup | undefined) {
  const starts = pickup ? matchup.starts[pickup.asset_id] : undefined;
  const addStarts = starts?.verified ? playableStarts(starts.added) : null;
  const dropStarts = starts?.verified ? playableStarts(starts.dropped) : null;
  const days =
    (Date.parse(matchup.end) - Date.parse(matchup.start)) / 86_400_000 + 1;
  return addStarts !== null &&
    dropStarts !== null &&
    addStarts <= days &&
    dropStarts <= days
    ? { addStarts, dropStarts }
    : null;
}

export function withFewerPickupStarts(
  matchup: Matchup,
  pickup: Pickup,
  missed: number,
) {
  const starts = confirmedStarts(matchup, pickup);
  if (!starts || starts.addStarts === 0) return null;
  return {
    ...matchup,
    starts: {
      ...matchup.starts,
      [pickup.asset_id]: {
        ...matchup.starts[pickup.asset_id],
        added: String(Math.max(0, starts.addStarts - missed)),
      },
    },
  };
}

export function evaluateMatchup(matchup: Matchup, pickup: Pickup | undefined) {
  const starts = confirmedStarts(matchup, pickup);
  return categories.map((category) => {
    const current = readTotals(matchup.score[0], category);
    const opponent = readTotals(matchup.score[1], category);
    const remaining = readTotals(matchup.remaining[0], category);
    const theirRemaining = readTotals(matchup.remaining[1], category);
    const baseline = rate(project(current, remaining, category), category);
    const projectedOpponent = rate(
      project(opponent, theirRemaining, category),
      category,
    );
    const change = pickup?.categories.find(
      (entry) => entry.stat === category.key,
    );
    const withPickup = starts
      ? rate(
          project(
            current,
            replace(
              remaining,
              change,
              category,
              starts.addStarts,
              starts.dropStarts,
            ),
            category,
          ),
          category,
        )
      : null;
    const mine =
      matchup.yahoo?.reported_rates?.[0]?.[category.key] ??
      rate(current, category);
    const theirs =
      matchup.yahoo?.reported_rates?.[1]?.[category.key] ??
      rate(opponent, category);
    return {
      category,
      mine,
      theirs,
      current:
        matchup.yahoo?.category_results?.[category.key] ??
        outcome(mine, theirs, category),
      baseline,
      projectedOpponent,
      withPickup,
      keep: outcome(baseline, projectedOpponent, category),
      swap: outcome(withPickup, projectedOpponent, category),
    };
  });
}

export function record(results: Result[]) {
  return results.reduce(
    (counts, item) => ({ ...counts, [item]: counts[item] + 1 }),
    { win: 0, loss: 0, tie: 0, unknown: 0 },
  );
}

const categoryPoints = { loss: 0, tie: 0.5, win: 1 };

export function comparePickups(
  matchup: Matchup,
  first: Pickup,
  second: Pickup,
  focus?: ReadonlySet<Stat>,
) {
  const firstResults = evaluateMatchup(matchup, first);
  const secondResults = evaluateMatchup(matchup, second);
  const firstEdges: string[] = [];
  const secondEdges: string[] = [];
  const sharedStats = new Set<Stat>();
  let difference = 0;
  for (const [index, { category, swap }] of firstResults.entries()) {
    if (focus && !focus.has(category.key)) continue;
    const other = secondResults[index].swap;
    if (swap === "unknown" || other === "unknown") continue;
    sharedStats.add(category.key);
    const delta = categoryPoints[swap] - categoryPoints[other];
    difference += delta;
    if (delta > 0) firstEdges.push(category.label);
    if (delta < 0) secondEdges.push(category.label);
  }
  return {
    firstEdges,
    secondEdges,
    shared: sharedStats.size,
    sharedStats,
    difference,
  };
}
