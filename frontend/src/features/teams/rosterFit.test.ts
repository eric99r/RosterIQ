import { expect, it } from "vitest";
import { rosterFit } from "./rosterFit";

const move: Parameters<typeof rosterFit>[0] = {
  incoming: { name: "Center", games: 2, scoring_issues: [] },
  outgoing: { name: "Guard", games: 4, scoring_issues: [] },
  scoring_format: "categories",
  points_average_change: null,
  checks: [],
  categories: [
    {
      key: "REB",
      direction: "higher",
      unit: "total",
      gained: 18,
      lost: 24,
      roster_change: null,
    },
    {
      key: "TO",
      direction: "lower",
      unit: "total",
      gained: 3,
      lost: 8,
      roster_change: null,
    },
    {
      key: "FT%",
      direction: "higher",
      unit: "percent",
      gained: 82,
      lost: 79,
      roster_change: -0.5,
    },
  ],
};

it("weighs per-game counting stats, fewer turnovers and the roster percentage by saved priorities", () => {
  expect(rosterFit(move, [])?.title).toContain("Center");
  expect(rosterFit(move, ["FT%"])?.title).toContain("Guard");
  expect(rosterFit(move, ["TO", "REB"])?.title).toContain("Center");
  expect(rosterFit(move, ["TO", "FT%"])?.title).toContain("Even");
});

it("withholds advice for a blocked move, missing roster rate, stale priority or scoring gap", () => {
  expect(
    rosterFit(
      { ...move, checks: [{ key: "slot", state: "blocked", detail: "Full" }] },
      [],
    ),
  ).toBeNull();
  expect(
    rosterFit(
      {
        ...move,
        categories: move.categories.map((item) => ({
          ...item,
          roster_change: null,
        })),
      },
      [],
    )?.title,
  ).toBe("No recommendation");
  expect(rosterFit(move, ["AST"])?.title).toBe("No recommendation");
  expect(
    rosterFit(
      {
        ...move,
        incoming: {
          ...move.incoming,
          scoring_issues: ["Missing scoring rule"],
        },
      },
      [],
    )?.title,
  ).toBe("No recommendation");
});

it("uses the league point average and reports ties", () => {
  const points = {
    ...move,
    scoring_format: "points",
    points_average_change: -1.25,
  };
  expect(rosterFit(points, [])?.title).toContain("Guard");
  expect(rosterFit(points, [])?.reason).toContain("1.25");
  expect(
    rosterFit({ ...points, points_average_change: 0 }, [])?.title,
  ).toContain("Even");
});
