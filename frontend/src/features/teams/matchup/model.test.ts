import { expect, it } from "vitest";
import {
  evaluateMatchup,
  newMatchup,
  type Matchup,
  type Pickup,
} from "./model";

it("separates a current-week streamer from a pickup that wins more future windows", () => {
  const weekly = {
    asset_id: "weekly",
    name: "Streamer",
    availability: "available",
    categories: [
      {
        stat: "points",
        added_rate: { value: 14, attempts: null },
        dropped_rate: { value: 10, attempts: null },
      },
    ],
  } satisfies Pickup;
  const longer = {
    ...weekly,
    asset_id: "longer",
    name: "Long-term pickup",
    categories: [
      { ...weekly.categories[0], added_rate: { value: 20, attempts: null } },
    ],
  } satisfies Pickup;
  const current = {
    ...newMatchup("Current matchup"),
    start: "2026-12-21",
    end: "2026-12-27",
    score: [{ points: "10" }, { points: "10" }],
    remaining: [{ points: "20" }, { points: "25" }],
    starts: {
      weekly: { added: "2", dropped: "2", verified: true },
      longer: { added: "1", dropped: "2", verified: true },
    },
  } satisfies ReturnType<typeof newMatchup>;
  const next = {
    ...current,
    start: "2026-12-28",
    end: "2027-01-03",
    starts: {
      weekly: { ...current.starts.weekly, added: "1" },
      longer: { ...current.starts.longer, added: "2" },
    },
  };
  const following = { ...next, start: "2027-01-04", end: "2027-01-10" };
  const points = (window: typeof current, player: Pickup) =>
    evaluateMatchup(window, player).find(
      ({ category }) => category.key === "points",
    );
  expect(points(current, weekly)).toMatchObject({
    current: "tie",
    keep: "loss",
    swap: "win",
  });
  expect(points(current, longer)?.swap).toBe("loss");
  const wins = (player: Pickup) =>
    [current, next, following].filter(
      (window) => points(window, player)?.swap === "win",
    ).length;
  expect(wins(weekly)).toBe(1);
  expect(wins(longer)).toBe(2);
});

it("weights shooting volume, protects completed stats and rejects unconfirmed starts", () => {
  const matchup: Matchup = {
    ...newMatchup("Current matchup"),
    start: "2026-12-21",
    end: "2026-12-27",
    score: [
      { field_goal_pct: "10", field_goal_pct_attempts: "20", turnovers: "5" },
      { field_goal_pct: "10", field_goal_pct_attempts: "20", turnovers: "5" },
    ],
    remaining: [
      { field_goal_pct: "5", field_goal_pct_attempts: "10", turnovers: "5" },
      { field_goal_pct: "5", field_goal_pct_attempts: "10", turnovers: "4" },
    ],
    starts: { manual: { added: "1", dropped: "1", verified: true } },
  };
  const pickup = {
    asset_id: "manual",
    name: "Swap",
    availability: "manual",
    categories: [
      {
        stat: "field_goal_pct",
        added_rate: { value: 4, attempts: 5 },
        dropped_rate: { value: 3, attempts: 5 },
      },
      {
        stat: "turnovers",
        added_rate: { value: 1, attempts: null },
        dropped_rate: { value: 3, attempts: null },
      },
    ],
  } satisfies Pickup;
  const [fg, ft, ...counting] = evaluateMatchup(matchup, pickup);
  expect(fg.mine).toBe(50);
  expect(fg.withPickup).toBeCloseTo((100 * 16) / 30);
  expect(ft.swap).toBe("unknown");
  expect(counting.at(-1)).toMatchObject({
    baseline: 10,
    withPickup: 8,
    keep: "loss",
    swap: "win",
  });
  matchup.starts.manual.verified = false;
  expect(evaluateMatchup(matchup, pickup)[0].swap).toBe("unknown");
  matchup.starts.manual.verified = true;
  matchup.starts.manual.dropped = "2";
  expect(evaluateMatchup(matchup, pickup)[0].swap).toBe("unknown");
});
