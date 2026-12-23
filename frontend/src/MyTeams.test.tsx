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
