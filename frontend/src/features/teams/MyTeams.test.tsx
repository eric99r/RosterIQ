import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import MyTeams from "./MyTeams";

const settings = {
  version: 1,
  configuration_complete: false,
  missing_settings: ["league_size"],
  settings: { league_size: null, scoring_format: null, roster_slots: null },
};
const teams = ["a", "b", "c"].map((id) => ({
  id,
  account: { platform: "sleeper", display_name: "Demo" },
  team: { name: `Team ${id}`, external_team_id: id },
  league: {
    platform: "sleeper",
    sport: "NFL",
    season: 2026,
    name: "Demo league",
    current_settings: settings,
  },
}));
const empty = (id: string) => ({
  managed_team_id: id,
  snapshot: null,
  settings_version: null,
  latest_attempt: null,
  freshness: "unknown",
  ownership_coverage: "unknown",
  entries: [],
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("distinguishes import-needed from unavailable connection and retries", async () => {
  let fail = true;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path.includes("managed-teams?"))
        return Response.json({ items: teams, total: 3 });
      return fail
        ? new Response("{}", { status: 503 })
        : Response.json(empty("a"));
    }),
  );
  const user = userEvent.setup();
  render(<MyTeams />);
  expect(
    await screen.findByText("Roster data unavailable.", { exact: false }),
  ).toBeVisible();
  expect(
    screen.queryByText(/No successful roster snapshot/),
  ).not.toBeInTheDocument();
  fail = false;
  await user.click(screen.getByRole("button", { name: "Retry roster" }));
  expect(
    await screen.findByText(/Import needed. No successful roster snapshot/),
  ).toBeVisible();
});

it("reviews the roster's imported settings version and keeps unknown limits explicit", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path.includes("managed-teams?")) {
        return Response.json({
          items: [
            {
              ...teams[0],
              league: {
                ...teams[0].league,
                current_settings: {
                  ...settings,
                  version: 4,
                  settings: { ...settings.settings, league_size: 10 },
                },
              },
            },
          ],
          total: 1,
        });
      }
      return Response.json({
        ...empty("a"),
        snapshot: {
          id: "synthetic",
          source: "sleeper",
          scope: "league",
          roster_count: 12,
          entry_count: 0,
          unresolved_at_import: 0,
          source_as_of: "2026-12-01T00:00:00Z",
          applied_at: "2026-12-01T00:00:00Z",
        },
        settings_version: {
          version: 3,
          configuration_complete: false,
          missing_settings: ["transactions.weekly_add_limit"],
          settings: {
            league_size: 12,
            scoring_format: "points",
            scoring_weights: { rec: 0, pass_td: 6, bonus_pass_yd_300: 3 },
            scoring_modifiers: [],
            roster_slots: [
              {
                slot: "SUPER_FLEX",
                kind: "starter",
                count: 1,
                eligible_positions: ["QB", "RB", "WR", "TE"],
              },
              { slot: "IR", kind: "injured", count: 2, eligible_positions: [] },
            ],
            lineup_locks: { mode: "game_start", details: null },
            waivers: { mode: "faab", details: { waiver_budget: 100 } },
            transactions: {
              weekly_add_limit: null,
              season_add_limit: { maximum: null },
            },
          },
        },
        ownership_coverage: "complete_league",
        freshness: "fresh",
      });
    }),
  );
  const user = userEvent.setup();
  render(<MyTeams />);
  await user.click(await screen.findByText(/League settings · version 3/));
  expect(screen.getByText("Imported from Sleeper")).toBeVisible();
  expect(screen.getByText(/League version 4 is newer/)).toBeVisible();
  expect(screen.getByText("12 teams · points")).toBeVisible();
  expect(screen.getByText("Reception").nextElementSibling).toHaveTextContent(
    "0",
  );
  expect(
    screen.getByText("Passing touchdown").nextElementSibling,
  ).toHaveTextContent("6");
  await user.click(screen.getByText("Scoring weights and bonuses (1)"));
  expect(
    screen.getByText("bonus pass yd 300").nextElementSibling,
  ).toHaveTextContent("3");
  expect(screen.getByText(/SUPER_FLEX/)).toHaveTextContent("QB/RB/WR/TE");
  expect(screen.getByText("Game start")).toBeVisible();
  expect(screen.getByText("FAAB")).toBeVisible();
  expect(screen.getByText("Weekly adds").nextElementSibling).toHaveTextContent(
    "Unknown",
  );
  expect(screen.getByText("Season adds").nextElementSibling).toHaveTextContent(
    "Unlimited",
  );
});

it("ignores an earlier team's late response and persists the selected internal ID", async () => {
  let release: (value: Response) => void = () => {};
  const slow = new Promise<Response>((resolve) => {
    release = resolve;
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path.includes("managed-teams?"))
        return Response.json({ items: teams, total: 3 });
      if (path.includes("/a/roster")) return slow;
      return Response.json({
        ...empty("b"),
        snapshot: {
          id: "snapshot",
          scope: "team",
          roster_count: 1,
          entry_count: 1,
          unresolved_at_import: 1,
          source_as_of: "2026-12-01T00:00:00Z",
          applied_at: "2026-12-02T00:00:00Z",
        },
        settings_version: settings,
        freshness: "stale",
        ownership_coverage: "team_only",
        latest_attempt: {
          status: "failed",
          ended_at: "2026-12-03T00:00:00Z",
          error_summary: "Previous roster retained",
          replayed: false,
        },
        entries: [
          {
            id: "entry",
            name: "Current team player",
            asset_type: "ATHLETE",
            canonical_id: null,
            slot: "IR",
            slot_kind: "injured",
            slot_index: 1,
            eligible_positions: null,
            status: "injured",
          },
        ],
      });
    }),
  );
  const user = userEvent.setup();
  render(<MyTeams />);
  await screen.findByRole("combobox", { name: "Active fantasy team" });
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Active fantasy team" }),
    "b",
  );
  expect(await screen.findByText("Current team player")).toBeVisible();
  expect(screen.getByText("Stale snapshot")).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Previous roster retained",
  );
  release(Response.json(empty("a")));
  await waitFor(() =>
    expect(screen.getByText("Current team player")).toBeVisible(),
  );
  expect(localStorage.getItem("rosteriq.activeManagedTeam")).toBe("b");
});

it("discovers a Sleeper roster, previews coverage and saves the selection", async () => {
  let connected = false;
  const fetchMock = vi.fn(async (path: string, options?: RequestInit) => {
    if (path.includes("managed-teams?"))
      return Response.json({
        items: connected ? [teams[0]] : [],
        total: connected ? 1 : 0,
      });
    if (path.endsWith("/sleeper/leagues"))
      return Response.json({
        account: { user_id: "100" },
        leagues: [{ league_id: "900", name: "Example league", size: 12 }],
      });
    if (path.endsWith("/sleeper/teams"))
      return Response.json([
        {
          roster_id: "1",
          user_id: "100",
          name: "Example roster",
          display_name: "Example manager",
          relation: "owner",
        },
      ]);
    if (path.endsWith("/sleeper/preview"))
      return Response.json({
        teams: 12,
        entries: 192,
        unresolved: 2,
        missing_settings: ["lineup_locks.mode"],
      });
    if (path.endsWith("/sleeper/sync")) {
      expect(JSON.parse(String(options?.body))).toMatchObject({
        league_id: "900",
        roster_id: "1",
        user_id: "100",
      });
      connected = true;
      return Response.json({ managed_team_id: "a" });
    }
    return Response.json(empty("a"));
  });
  vi.stubGlobal("fetch", fetchMock);
  const user = userEvent.setup();
  render(<MyTeams />);
  await user.click(screen.getByRole("button", { name: "Connect Sleeper" }));
  await user.type(
    screen.getByLabelText("Sleeper username or user ID"),
    "example",
  );
  await user.click(screen.getByRole("button", { name: "Discover leagues" }));
  await user.click(
    await screen.findByRole("button", { name: "Find managed teams" }),
  );
  await user.click(await screen.findByRole("button", { name: "Preview sync" }));
  expect(await screen.findByText("192")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Connect & sync" }));
  expect(await screen.findByRole("heading", { name: "Team a" })).toBeVisible();
});
