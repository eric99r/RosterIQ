import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import HistoricalScoring from "./HistoricalScoring";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("uses the displayed snapshot and shows incomplete scoring without a total", async () => {
  const fetch = vi.fn(async () =>
    Response.json({
      status: "incomplete",
      player_name: "Matched receiver",
      season: 2026,
      settings_version: 2,
      scoring_source: "espn",
      scoring_format: "points",
      games_observed: 1,
      nba_games_excluded: 0,
      complete_games: 0,
      points_total: null,
      points_average: null,
      issues: ["Unsupported scoring modifier espn:points_overrides"],
      games: [
        {
          game_id: "1",
          gameday: "2026-10-04",
          week: 4,
          opponent: "SEA",
          points: null,
          missing_stats: [],
          contributions: [{ rule: "espn:53", stat: "receptions", points: 5 }],
        },
      ],
      categories: [],
    }),
  );
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  render(
    <HistoricalScoring
      managedId="saved-team"
      snapshotId="saved-snapshot"
      players={[
        { name: "Unmatched player", canonical_id: null },
        { name: "Matched receiver", canonical_id: "matched-receiver" },
      ]}
    />,
  );
  const picker = screen.getByRole("combobox", { name: "Roster player" });
  expect(within(picker).getAllByRole("option")).toHaveLength(1);
  await user.click(
    screen.getByRole("button", { name: "Calculate historical scoring" }),
  );

  expect(fetch.mock.calls).toHaveLength(1);
  expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining(
      "/managed-teams/saved-team/historical-scoring?asset_id=matched-receiver&snapshot_id=saved-snapshot",
    ),
    expect.anything(),
  );
  expect(await screen.findByText(/Unsupported scoring modifier/)).toBeVisible();
  expect(screen.getAllByText("Unavailable")).toHaveLength(3);
  await user.click(screen.getByText("View contributions"));
  expect(screen.getByText(/espn:53.*receptions.*5/)).toBeVisible();
});
