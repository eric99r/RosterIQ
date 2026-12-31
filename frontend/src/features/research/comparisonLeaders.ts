// Only rank stats with a clear direction. Minutes, attempts and opportunity
// shares provide context and don't count as wins.
const labels: Record<string, string> = {
  points: "PTS",
  rebounds: "REB",
  assists: "AST",
  steals: "STL",
  blocks: "BLK",
  three_point_field_goals_made: "3PM",
  turnovers: "TO",
  field_goal_pct: "FG%",
  free_throw_pct: "FT%",
  fantasy_points_ppr: "PPR",
  passing_yards: "Pass yards",
  passing_tds: "Pass TD",
  passing_interceptions: "INT thrown",
  rushing_yards: "Rush yards",
  rushing_tds: "Rush TD",
  receptions: "REC",
  receiving_yards: "Rec yards",
  receiving_tds: "Rec TD",
  fumbles_lost_total: "Fumbles lost",
  fg_made: "FG made",
  pat_made: "PAT",
  completion_pct: "Comp%",
  catch_pct: "Catch%",
  sacks: "Sacks",
  interceptions: "INT",
  defensive_tds: "Def TD",
  special_teams_tds: "ST TD",
  safeties: "Safeties",
  blocked_punts: "Blocked punts",
  blocked_field_goals: "Blocked FG",
  blocked_extra_points: "Blocked PAT",
  scoreboard_points_against: "Points against",
};

const lower = new Set([
  "turnovers",
  "passing_interceptions",
  "fumbles_lost_total",
  "scoreboard_points_against",
]);

export type Basis = "averages" | "stats";
const displayPrecision = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 2,
  useGrouping: false,
});

interface Sample {
  logs: number;
  stats: Record<string, number | null>;
  averages: Record<string, number | null>;
  rates: Record<string, { value: number | null }>;
}

export function comparisonLeaders(samples: Sample[], basis: Basis) {
  const byMetric = new Map<string, number[]>();
  const byPlayer = samples.map(() => [] as string[]);
  if (samples.length < 2) return { byMetric, byPlayer };

  for (const [key, label] of Object.entries(labels)) {
    const values: number[] = [];
    for (const sample of samples) {
      // Avoid crediting non-passers with zero interceptions.
      if (
        !sample.logs ||
        (key === "passing_interceptions" && !sample.stats.attempts)
      )
        break;
      const value = sample.rates[key]?.value ?? sample[basis][key];
      // The aggregate API returns null for incomplete metrics and undefined rates.
      if (value == null || !Number.isFinite(value)) break;
      // Don't declare a winner when the displayed values are identical.
      values.push(Number(displayPrecision.format(value)));
    }
    if (values.length !== samples.length) continue;
    const best = lower.has(key) ? Math.min(...values) : Math.max(...values);
    const leaders = values.flatMap((value, i) => (value === best ? [i] : []));
    if (leaders.length === samples.length) continue;
    byMetric.set(key, leaders);
    for (const i of leaders)
      byPlayer[i].push(leaders.length > 1 ? label + " (tie)" : label);
  }
  return { byMetric, byPlayer };
}
