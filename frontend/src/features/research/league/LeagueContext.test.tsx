import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { LeagueBadge, LeagueControls } from "./LeagueContext";
import { useLeagueResearch } from "./useLeagueResearch";

const teams = [
  {
    id: "old",
    team: { name: "Old ESPN team" },
    league: { sport: "NFL", platform: "espn", season: 2025 },
  },
  {
    id: "espn",
    team: { name: "Current ESPN team" },
    league: { sport: "NFL", platform: "espn", season: 2026 },
  },
  {
    id: "sleeper",
    team: { name: "Sleeper team" },
    league: { sport: "NFL", platform: "sleeper", season: 2026 },
  },
  {
    id: "yahoo",
    team: { name: "Yahoo team" },
    league: { sport: "NBA", platform: "yahoo", season: 2026 },
  },
];

function Research({
  sport = "NFL",
  season = 2026,
}: {
  sport?: "NFL" | "NBA";
  season?: number;
}) {
  const league = useLeagueResearch(sport, season);
  const players = ["sample", "other"].filter((id) =>
    league.matches(league.statistical(id)),
  );
  return (
    <>
      <LeagueControls league={league} count={2} visible={players.length} />
      <ul aria-label="Results">
        {players.map((id) => (
          <li key={id}>
            {id} <LeagueBadge badge={league.statistical(id)} />
          </li>
        ))}
      </ul>
    </>
  );
}

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("filters positive evidence and changes context by team, platform and season", async () => {
  const fetcher = vi.fn(async (path: string) => {
    if (path.includes("managed-teams?"))
      return Response.json({ items: teams, total: teams.length });
    const sleeper = path.includes("/sleeper/");
    const live = path.includes("availability_offset");
    return Response.json({
      snapshot_id: "snapshot",
      freshness: sleeper ? "stale" : "fresh",
      coverage: sleeper ? "team_only" : "complete_league",
      settings_version: 2,
      scoring_format: "points",
      missing_settings: ["scoring_modifiers"],
      provider_status: sleeper
        ? "unsupported"
        : live
          ? "unavailable"
          : "unchecked",
      entries: [
        {
          asset_id: "id",
          asset_type: "ATHLETE",
          statistical_key: "sample",
          status: "owned",
          on_my_team: true,
          eligible_positions: ["RB", "FLEX"],
        },
      ],
    });
  });
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  const { rerender } = render(<Research />);
  await user.click(screen.getByRole("button", { name: "Use my league" }));
  const picker = screen.getByRole("combobox", { name: "Active league team" });
  await within(picker).findByRole("option", { name: /Current ESPN team/ });
  expect(within(picker).queryByText(/Yahoo team/)).toBeNull();
  await user.selectOptions(picker, "old");
  expect(screen.getByText(/different season/)).toBeVisible();
  expect(fetcher.mock.calls.some(([path]) => path.includes("/old/"))).toBe(
    false,
  );
  await user.selectOptions(picker, "espn");
  expect(
    await screen.findByText(/On my team · Eligible RB\/FLEX/),
  ).toBeVisible();
  await user.selectOptions(
    screen.getByRole("combobox", { name: /League availability/ }),
    "available",
  );
  expect(
    screen.getByText(
      "0 of 2 research results on this page match the league filter.",
    ),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Check provider availability" }),
  );
  expect(
    await screen.findByText(/provider availability check failed/),
  ).toBeVisible();
  expect(
    fetcher.mock.calls.some(([path]) => path.includes("snapshot_id=snapshot")),
  ).toBe(true);

  await user.selectOptions(picker, "sleeper");
  expect(await screen.findByText(/Partial snapshot/)).toBeVisible();
  expect(screen.getByText(/Stale roster · Eligible/)).toBeVisible();
  expect(
    within(screen.getByRole("list", { name: "Results" })).getByText("Unknown"),
  ).toBeVisible();
  expect(localStorage.getItem("rosteriq.activeManagedTeam")).toBe("sleeper");
  rerender(<Research sport="NBA" />);
  expect(within(picker).queryByText(/Sleeper team/)).toBeNull();
  await user.selectOptions(picker, "yahoo");
  expect(await screen.findByText(/Complete league snapshot/)).toBeVisible();
  expect(
    fetcher.mock.calls.some(([path]) =>
      path.includes("/yahoo/research-context"),
    ),
  ).toBe(true);
});
