import { expect, it } from "vitest";
import { comparisonLeaders } from "./comparisonLeaders";

function sample(
  stats: Record<string, number | null>,
  logs = 1,
  shooting: number | null = null,
) {
  return {
    logs,
    stats,
    averages: Object.fromEntries(
      Object.entries(stats).map(([key, value]) => [
        key,
        value == null ? null : value / logs,
      ]),
    ),
    rates: { field_goal_pct: { value: shooting } },
  };
}

it("changes counting leaders with the basis and keeps weighted percentages", () => {
  const players = [
    sample({ points: 45, turnovers: 4, minutes: 120 }, 3, 49),
    sample({ points: 36, turnovers: 3, minutes: 60 }, 2, 50),
  ];
  expect(comparisonLeaders(players, "averages").byPlayer).toEqual([
    ["TO"],
    ["PTS", "FG%"],
  ]);
  expect(comparisonLeaders(players, "stats").byPlayer).toEqual([
    ["PTS"],
    ["TO", "FG%"],
  ]);
});

it("marks shared leads but skips all-way ties, missing values and empty samples", () => {
  const rows = [
    sample({ points: 1.002, assists: 1, turnovers: 0 }),
    sample({ points: 1.001, assists: 1, turnovers: 1 }),
    sample({ points: 0, assists: 1, turnovers: null }),
  ];
  expect(comparisonLeaders(rows, "stats").byPlayer).toEqual([
    ["PTS (tie)"],
    ["PTS (tie)"],
    [],
  ]);
  expect(
    comparisonLeaders([...rows, sample({ points: 0 }, 0)], "stats").byMetric
      .size,
  ).toBe(0);
  expect(comparisonLeaders(rows.slice(0, 1), "stats").byMetric.size).toBe(0);
});

it("separates interceptions thrown from D/ST takeaways and skips non-passers", () => {
  const qb = (attempts: number, picks: number) =>
    sample({ attempts, passing_interceptions: picks });
  expect(comparisonLeaders([qb(20, 1), qb(15, 0)], "stats").byPlayer).toEqual([
    [],
    ["INT thrown"],
  ]);
  expect(comparisonLeaders([qb(20, 1), qb(0, 0)], "stats").byMetric.size).toBe(
    0,
  );
  expect(
    comparisonLeaders(
      [
        sample({ interceptions: 1, scoreboard_points_against: 10 }),
        sample({ interceptions: 2, scoreboard_points_against: 17 }),
      ],
      "averages",
    ).byPlayer,
  ).toEqual([["Points against"], ["INT"]]);
});
