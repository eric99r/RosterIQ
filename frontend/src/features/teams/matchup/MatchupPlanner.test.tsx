import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import MatchupPlanner from "./MatchupPlanner";
import { newMatchup, type Pickup } from "./model";

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("loads a Yahoo lineup for the selected date without changing the matchup", async () => {
  const get = vi.fn(async (path: string, init: RequestInit) => {
    expect(path).toContain(
      "/yahoo/managed-teams/demo/lineup?lineup_date=2026-12-23",
    );
    expect(init.method).toBe("GET");
    return Response.json({
      lineup_date: "2026-12-23",
      observed_at: "2026-12-22T20:00:00Z",
      team_name: "Example Team",
      entries: [
        {
          provider_player_id: "1",
          name: "Example Guard",
          slot: "PG",
          slot_kind: "starter",
        },
        {
          provider_player_id: "2",
          name: "Example Center",
          slot: "BN",
          slot_kind: "bench",
        },
      ],
    });
  });
  vi.stubGlobal("fetch", get);
  const user = userEvent.setup();
  render(<MatchupPlanner managedId="demo" dropId="" pickups={[]} yahoo />);
  fireEvent.change(screen.getByLabelText("Matchup start"), {
    target: { value: "2026-12-21" },
  });
  fireEvent.change(screen.getByLabelText("Matchup end"), {
    target: { value: "2026-12-27" },
  });
  await user.click(screen.getByText("Check Yahoo lineup by date"));
  const dateInput = screen.getByLabelText("Yahoo lineup date");
  expect(dateInput).toHaveValue("2026-12-21");
  fireEvent.change(dateInput, { target: { value: "2026-12-28" } });
  const load = screen.getByRole("button", { name: "Load Yahoo lineup" });
  expect(load).toBeDisabled();
  fireEvent.change(dateInput, { target: { value: "2026-12-23" } });
  await user.click(load);
  const lineup = await screen.findByRole("table", {
    name: "Example Team · 2026-12-23",
  });
  expect(
    within(lineup).getByRole("row", { name: /Example Guard.*Starting slot/ }),
  ).toBeVisible();
  expect(
    within(lineup).getByRole("row", { name: /Example Center.*Bench/ }),
  ).toBeVisible();
  expect(screen.getByLabelText("Matchup start")).toHaveValue("2026-12-21");
  fireEvent.change(dateInput, { target: { value: "2026-12-24" } });
  expect(lineup).not.toBeInTheDocument();
  expect(get).toHaveBeenCalledTimes(1);
});

it("compares a streamer with a longer-term pickup using shared category evidence", async () => {
  const pickups: Pickup[] = [
    {
      asset_id: "stream",
      name: "Streamer",
      availability: "available",
      categories: [],
    },
    {
      asset_id: "long",
      name: "Long-term pickup",
      availability: "available",
      categories: [],
    },
  ];
  for (const [index, pickup] of pickups.entries()) {
    pickup.categories.push({
      stat: "points",
      added_rate: { value: index === 0 ? 14 : 20, attempts: null },
      dropped_rate: { value: 10, attempts: null },
    });
  }
  const current = {
    ...newMatchup("Current matchup"),
    start: "2026-12-21",
    end: "2026-12-27",
    score: [{ points: "0" }, { points: "0" }],
    remaining: [{ points: "20" }, { points: "25" }],
    starts: {
      "saved/drop/stream": { added: "2", dropped: "2", verified: true },
      "saved/drop/long": { added: "1", dropped: "2", verified: true },
    },
  };
  const next = {
    ...current,
    label: "Next week",
    start: "2026-12-28",
    end: "2027-01-03",
    starts: {
      "saved/drop/stream": { added: "1", dropped: "2", verified: true },
      "saved/drop/long": { added: "2", dropped: "2", verified: true },
    },
  };
  const following = {
    ...next,
    label: "Following week",
    start: "2027-01-04",
    end: "2027-01-10",
  };
  const incomplete = {
    ...following,
    label: "Unconfirmed week",
    start: "2027-01-11",
    end: "2027-01-17",
    starts: { "saved/drop/stream": next.starts["saved/drop/stream"] },
  };
  localStorage.setItem(
    "rosteriq.nbaMatchups.v1.demo",
    JSON.stringify({
      mode: "categories",
      matchups: [current, next, following, incomplete],
    }),
  );

  const user = userEvent.setup();
  render(
    <MatchupPlanner
      managedId="demo"
      snapshotId="saved"
      dropId="drop"
      pickups={pickups}
    />,
  );
  await user.selectOptions(screen.getByLabelText("Pickup to model"), "stream");
  await user.selectOptions(
    screen.getByLabelText("Compare with another pickup"),
    "long",
  );
  const comparison = screen.getByRole("region", {
    name: "Pickup comparison across matchups",
  });
  expect(
    within(comparison).getByText("Current matchup edge · Streamer by 1"),
  ).toBeVisible();
  expect(
    within(comparison).getByText(
      "Upcoming matchup edge · Long-term pickup by 2 across 2 of 3 saved upcoming matchups",
    ),
  ).toBeVisible();
  expect(
    within(comparison).getByText("Streamer by 1 · 1/9 categories"),
  ).toBeVisible();
  expect(
    within(comparison).getByText("Needs shared category estimates"),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Model Long-term pickup instead" }),
  );
  expect(screen.getByLabelText("Pickup to model")).toHaveValue("long");
  expect(screen.getByLabelText("Compare with another pickup")).toHaveValue(
    "stream",
  );
});

it("previews both remaining rosters and preserves manual values where evidence is missing", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const url = new URL(path, "http://localhost");
      expect(url.pathname).toContain("/managed-teams/demo/matchup-baseline");
      expect(init.method).toBe("GET");
      const opponents = [
        { id: "opp", name: "Example opponent", roster_available: true },
      ];
      if (!url.searchParams.has("opponent_id")) {
        return Response.json({
          status: "choose_opponent",
          opponents,
          checks: [],
        });
      }
      expect(url.searchParams.get("opponent_id")).toBe("opp");
      expect(url.searchParams.get("date_from")).toBe("2026-12-21");
      expect(url.searchParams.get("date_to")).toBe("2026-12-27");
      return Response.json({
        status: "estimated",
        opponents,
        checks: [],
        from_date: "2026-12-22",
        through_date: "2026-12-27",
        sample_from: "2026-11-19",
        sample_through: "2026-12-18",
        own: {
          name: "Your team",
          starts: 8,
          totals: {
            points: 40,
            field_goal_pct: 11,
            field_goal_pct_attempts: 20,
          },
          missing_categories: ["free_throw_pct"],
        },
        opponent: {
          name: "Example opponent",
          starts: 7,
          totals: { points: 42 },
          missing_categories: ["free_throw_pct"],
        },
      });
    }),
  );
  const user = userEvent.setup();
  render(
    <MatchupPlanner
      managedId="demo"
      snapshotId="saved"
      dropId=""
      pickups={[]}
    />,
  );
  fireEvent.change(screen.getByLabelText("Matchup start"), {
    target: { value: "2026-12-21" },
  });
  fireEvent.change(screen.getByLabelText("Matchup end"), {
    target: { value: "2026-12-27" },
  });
  await user.click(screen.getByText("Enter remaining production estimates"));
  fireEvent.change(screen.getByLabelText("Remaining your team FT% attempts"), {
    target: { value: "12" },
  });
  await user.click(
    screen.getByRole("button", { name: "Load league opponents" }),
  );
  await user.selectOptions(
    await screen.findByLabelText("Opponent roster"),
    "opp",
  );
  await user.click(
    screen.getByRole("button", { name: "Preview remaining totals" }),
  );
  await expect(
    await screen.findByRole("table", { name: "Estimated remaining totals" }),
  ).toBeVisible();
  expect(screen.getByLabelText("Remaining your team PTS")).toHaveValue(null);
  await user.click(
    screen.getByRole("button", { name: "Use estimated totals" }),
  );
  expect(screen.getByLabelText("Remaining your team PTS")).toHaveValue(40);
  expect(screen.getByLabelText("Remaining opponent PTS")).toHaveValue(42);
  expect(screen.getByLabelText("Remaining your team FG% attempts")).toHaveValue(
    20,
  );
  expect(screen.getByLabelText("Remaining your team FT% attempts")).toHaveValue(
    12,
  );
});

it("uses schedule estimates for the selected swap but keeps confirmation manual", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const url = new URL(path, "http://localhost");
      expect(url.pathname).toContain("/managed-teams/demo/start-estimate");
      expect(url.searchParams.get("add_id")).toBe("add");
      expect(url.searchParams.get("drop_id")).toBe("drop");
      expect(url.searchParams.get("availability_offset")).toBe("25");
      expect(url.searchParams.get("available_on")).toBe("2026-12-25");
      expect(init.method).toBe("GET");
      return Response.json({
        status: "estimated",
        effective_on: "2026-12-25",
        pickup_starts: 1,
        drop_starts: 0,
        checks: [
          {
            key: "waivers",
            state: "review",
            detail: "Waiver timing needs confirmation",
          },
        ],
        days: [{ date: "2026-12-25", pickup: "fits", drop: "off" }],
      });
    }),
  );
  const user = userEvent.setup();
  render(
    <MatchupPlanner
      managedId="demo"
      snapshotId="saved"
      dropId="drop"
      availabilityOffset={25}
      pickups={[
        {
          asset_id: "add",
          name: "Example center",
          availability: "waivers",
          categories: [],
        },
      ]}
    />,
  );
  fireEvent.change(screen.getByLabelText("Matchup start"), {
    target: { value: "2026-12-21" },
  });
  fireEvent.change(screen.getByLabelText("Matchup end"), {
    target: { value: "2026-12-27" },
  });
  await user.selectOptions(screen.getByLabelText("Pickup to model"), "add");
  await user.click(screen.getByText("Estimate usable starts"));
  const load = screen.getByRole("button", {
    name: "Check schedule and lineup fit",
  });
  expect(load).toBeDisabled();
  fireEvent.change(screen.getByLabelText("First usable date after waivers"), {
    target: { value: "2026-12-25" },
  });
  await user.click(load);
  expect(await screen.findByText("Start fits")).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Use estimated starts" }),
  );
  expect(screen.getByLabelText("Usable starts for pickup")).toHaveValue(1);
  expect(screen.getByLabelText("Usable starts lost with drop")).toHaveValue(0);
  expect(
    screen.getByRole("checkbox", { name: /I checked eligible slots/ }),
  ).not.toBeChecked();
});

it("previews Yahoo week data and uses the matched roster even after a score edit", async () => {
  const get = vi.fn(async (path: string, init: RequestInit) => {
    expect(init.method).toBe("GET");
    const url = new URL(path, "http://localhost");
    if (url.pathname.endsWith("/matchup-baseline")) {
      expect(url.searchParams.get("snapshot_id")).toBe("saved");
      const opponents = [
        { id: "other", name: "Renamed Team", roster_available: true },
        { id: "yahoo-opponent", name: "Renamed Team", roster_available: true },
      ];
      if (!url.searchParams.has("opponent_id")) {
        return Response.json({
          status: "choose_opponent",
          opponents,
          checks: [],
        });
      }
      expect(url.searchParams.get("opponent_id")).toBe("yahoo-opponent");
      expect(url.searchParams.get("date_from")).toBe("2024-12-09");
      expect(url.searchParams.get("date_to")).toBe("2024-12-15");
      return Response.json({
        status: "estimated",
        opponents,
        checks: [],
        own: { name: "My NBA team", starts: 0, totals: { points: 0 } },
        opponent: { name: "Renamed Team", starts: 0, totals: { points: 0 } },
      });
    }
    expect(path).toContain("/yahoo/managed-teams/yahoo/scoreboard?week=8");
    return Response.json({
      week: 8,
      mode: "one_win",
      status: "final",
      starts_on: "2024-12-09",
      ends_on: "2024-12-15",
      observed_at: "2024-12-16T00:00:00Z",
      own: {
        name: "My NBA team",
        totals: {
          points: 138,
          turnovers: 0,
          field_goal_pct: 50,
          field_goal_pct_attempts: 100,
        },
        reported_rates: { free_throw_pct: 75 },
      },
      opponent: {
        name: "Opponent",
        totals: { points: 121, turnovers: 0 },
        reported_rates: { free_throw_pct: 87.5 },
      },
      opponent_team_id: "yahoo-opponent",
      category_results: {
        points: "win",
        turnovers: "tie",
        free_throw_pct: "loss",
      },
      final_result: "win",
    });
  });
  vi.stubGlobal("fetch", get);
  const user = userEvent.setup();
  render(
    <MatchupPlanner
      managedId="yahoo"
      snapshotId="saved"
      dropId=""
      pickups={[]}
      yahoo
    />,
  );
  fireEvent.change(screen.getByLabelText("Matchup start"), {
    target: { value: "2024-12-01" },
  });
  await user.click(screen.getByText("Load a Yahoo scoreboard"));
  fireEvent.change(screen.getByLabelText("Yahoo matchup week"), {
    target: { value: "8" },
  });
  await user.click(
    screen.getByRole("button", { name: "Preview Yahoo scoreboard" }),
  );
  expect(
    await screen.findByText("Week 8 · My NBA team vs Opponent"),
  ).toBeVisible();
  expect(screen.getByLabelText("Matchup start")).toHaveValue("2024-12-01");
  await user.click(
    screen.getByRole("button", { name: "Use Yahoo scoreboard" }),
  );
  expect(screen.getByLabelText("Matchup start")).toHaveValue("2024-12-09");
  expect(screen.getByLabelText("Scoring")).toHaveValue("one_win");
  expect(screen.getByText("Yahoo final result win")).toBeVisible();
  let scores = screen.getByRole("table", {
    name: "Category margins and estimated outcomes",
  });
  expect(within(scores).getByText("75% vs 87.5%")).toBeVisible();
  await user.click(screen.getByText("Enter current scoreboard"));
  expect(screen.getByLabelText("Current your team FT% attempts")).toHaveValue(
    null,
  );
  expect(screen.getByLabelText("Current your team FG% attempts")).toHaveValue(
    100,
  );
  fireEvent.change(screen.getByLabelText("Current your team PTS"), {
    target: { value: "139" },
  });
  scores = screen.getByRole("table", {
    name: "Category margins and estimated outcomes",
  });
  expect(within(scores).getByText("139 vs 121")).toBeVisible();
  expect(screen.queryByText("Yahoo final result win")).toBeNull();
  expect(get).toHaveBeenCalledTimes(1);

  await user.click(screen.getByText("Enter remaining production estimates"));
  await user.click(
    screen.getByRole("button", { name: "Load saved Yahoo opponent" }),
  );
  expect(
    await screen.findByText("Matched Yahoo opponent · Renamed Team"),
  ).toBeVisible();
  expect(screen.queryByLabelText("Opponent roster")).toBeNull();
  await user.click(
    screen.getByRole("button", { name: "Preview remaining totals" }),
  );
  expect(
    await screen.findByRole("table", { name: "Estimated remaining totals" }),
  ).toBeVisible();

  fireEvent.change(screen.getByLabelText("Matchup end"), {
    target: { value: "2024-12-16" },
  });
  await user.click(
    screen.getByRole("button", { name: "Load league opponents" }),
  );
  expect(await screen.findByLabelText("Opponent roster")).toHaveValue("");
});

it("plans a manual swap without provider access and keeps matchup inputs after reload", async () => {
  const user = userEvent.setup();
  const planner = <MatchupPlanner managedId="demo" dropId="" pickups={[]} />;
  const { unmount } = render(planner);
  const input = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  input("Matchup start", "2026-12-21");
  input("Matchup end", "2026-12-27");
  await user.click(screen.getByText("Enter current scoreboard"));
  input("Current your team PTS", "10");
  input("Current opponent PTS", "10");
  await user.click(screen.getByText("Enter remaining production estimates"));
  input("Remaining your team PTS", "20");
  input("Remaining opponent PTS", "25");
  await user.selectOptions(screen.getByLabelText("Pickup to model"), "manual");
  await user.click(screen.getByText("Enter player estimates per game"));
  input("Per game pickup PTS", "14");
  input("Per game drop PTS", "10");
  input("Usable starts for pickup", "2");
  input("Usable starts lost with drop", "2");
  const table = screen.getByRole("table", {
    name: "Category margins and estimated outcomes",
  });
  const row = within(table).getByRole("row", { name: /^PTS/ });
  expect(within(row).queryByText(/Could swing/)).toBeNull();
  await user.click(
    screen.getByRole("checkbox", { name: /I checked eligible slots/ }),
  );
  expect(within(row).getByText(/Could swing/)).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Add upcoming matchup" }),
  );
  expect(
    screen.getByRole("table", { name: "Same pickup across saved matchups" }),
  ).toBeVisible();
  unmount();
  render(planner);
  expect(screen.getByLabelText("Matchup start")).toHaveValue("2026-12-21");
  expect(
    within(
      screen.getByRole("table", {
        name: "Category margins and estimated outcomes",
      }),
    ).getByText("10 vs 10"),
  ).toBeVisible();
});

it("adds an unstarted Yahoo week without replacing the current plan or duplicating it", async () => {
  const team = { name: "Example team", totals: {}, reported_rates: {} };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      expect(path).toContain("/yahoo/managed-teams/yahoo/scoreboard?week=9");
      return Response.json({
        week: 9,
        mode: "one_win",
        status: "scheduled",
        before_start: true,
        starts_on: "2026-12-28",
        ends_on: "2027-01-03",
        observed_at: "2026-12-22T20:00:00Z",
        own: team,
        opponent: { ...team, name: "Upcoming opponent" },
        opponent_team_id: "saved-opponent",
        category_results: {},
        final_result: null,
      });
    }),
  );
  localStorage.setItem(
    "rosteriq.nbaMatchups.v1.yahoo",
    JSON.stringify({
      mode: "categories",
      matchups: [
        {
          ...newMatchup("Current matchup"),
          start: "2026-12-21",
          end: "2026-12-27",
          score: [{ points: "55" }, { points: "60" }],
          remaining: [{ points: "15" }, { points: "20" }],
        },
      ],
    }),
  );
  const user = userEvent.setup();
  render(<MatchupPlanner managedId="yahoo" dropId="" pickups={[]} yahoo />);
  const matchup = screen.getByLabelText("Matchup");

  async function previewUpcoming() {
    await user.click(screen.getByText("Load a Yahoo scoreboard"));
    fireEvent.change(screen.getByLabelText("Yahoo matchup week"), {
      target: { value: "9" },
    });
    await user.click(
      screen.getByRole("button", { name: "Preview Yahoo scoreboard" }),
    );
  }

  await previewUpcoming();
  await user.click(
    await screen.findByRole("button", { name: "Add as upcoming matchup" }),
  );
  expect(matchup).toHaveValue("1");
  expect(screen.getByLabelText("Matchup start")).toHaveValue("2026-12-28");
  expect(screen.getByLabelText("Scoring")).toHaveValue("categories");
  expect(screen.getByLabelText("Current your team PTS")).toHaveValue(0);
  expect(screen.getByLabelText("Current opponent FG% attempts")).toHaveValue(0);

  await user.selectOptions(matchup, "0");
  expect(screen.getByLabelText("Current your team PTS")).toHaveValue(55);
  expect(screen.getByLabelText("Remaining opponent PTS")).toHaveValue(20);
  await previewUpcoming();
  expect(
    screen.queryByRole("button", { name: "Add as upcoming matchup" }),
  ).toBeNull();
  await user.click(
    await screen.findByRole("button", { name: "Open saved matchup" }),
  );
  expect(matchup).toHaveValue("1");
  expect(within(matchup).getAllByRole("option")).toHaveLength(2);
});
