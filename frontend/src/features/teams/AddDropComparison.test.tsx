import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import AddDropComparison, { SelectedMovePreview } from "./AddDropComparison";
import type { Managed } from "./teamSelection";

const team: Managed = {
  id: "test-team",
  account: { platform: "yahoo", display_name: "Example account" },
  team: { name: "Example team", external_team_id: "example" },
  league: {
    name: "Example league",
    platform: "yahoo",
    sport: "NBA",
    season: 2026,
    current_settings: {
      version: 2,
      configuration_complete: false,
      missing_settings: [],
      settings: {
        league_size: 12,
        scoring_format: "categories",
        roster_slots: null,
      },
    },
  },
};
const roster = [
  {
    canonical_id: "drop",
    name: "Test roster center",
    slot: "C",
    slot_kind: "starter",
  },
  {
    canonical_id: "injured",
    name: "Injured center",
    slot: "IL",
    slot_kind: "injured",
  },
];

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("ranks fresh candidates for the chosen drop and selects a cross-position replacement", async () => {
  localStorage.setItem("rosteriq.categoryPriorities.test-team", '["FG%"]');
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, options?: RequestInit) => {
      expect(options?.method).toBe("GET");
      if (path.includes("/research-context"))
        return Response.json(providerPage());
      const url = new URL(path, "http://localhost");
      expect(url.pathname).toContain("/replacement-rankings");
      expect(url.searchParams.get("drop_id")).toBe("drop");
      expect(url.searchParams.getAll("priority")).toEqual(["FG%"]);
      return Response.json({
        provider_status: "checked",
        observed_at: null,
        next_offset: null,
        priorities: ["FG%"],
        outgoing_games: 3,
        items: [
          {
            asset_id: "fresh",
            name: "Available center",
            availability: "waivers",
            rank: 1,
            games: 4,
            from_date: "2026-11-01",
            through_date: "2026-11-07",
            improved: ["FG%"],
            worsened: [],
            unknown: [],
            checks: [],
            categories: [{ key: "FG%", unit: "percent", roster_change: 0.8 }],
            slot_moves: [
              { player: "Example guard", from_slot: "Util", to_slot: "PG" },
              { player: "Available center", from_slot: null, to_slot: "Util" },
            ],
          },
        ],
      });
    }),
  );
  const user = userEvent.setup();
  render(
    <AddDropComparison
      team={team}
      snapshotId="test-snapshot"
      roster={roster}
      categoryKeys={["FG%"]}
    />,
  );
  await user.click(
    screen.getByRole("button", { name: "Check available players" }),
  );
  await user.selectOptions(
    await screen.findByLabelText("Player to drop"),
    "drop",
  );
  await user.click(
    screen.getByRole("button", { name: "Rank NBA replacements" }),
  );
  const region = await screen.findByRole("region", {
    name: "NBA replacement rankings",
  });
  await user.click(within(region).getByText(/#1 · Available center · Waivers/));
  expect(
    within(region).getByText("Move Example guard from Util to PG"),
  ).toBeVisible();
  await user.click(
    within(region).getByRole("button", {
      name: "Select Available center for comparison",
    }),
  );
  expect(screen.getByLabelText("Player to add")).toHaveValue("fresh");
});

it("compares verified candidates with the chosen roster slot and shows personal priorities", async () => {
  localStorage.setItem("rosteriq.categoryPriorities.test-team", '["FG%"]');
  const fetcher = vi.fn(async (path: string) =>
    Response.json(
      path.includes("/research-context")
        ? {
            provider_status: "checked",
            next_offset: null,
            entries: [
              { asset_id: "add", name: "Test center", status: "waivers" },
            ],
          }
        : {
            settings_version: 2,
            season: 2026,
            league_size: 12,
            scoring_format: "categories",
            availability: "waivers",
            checks: [
              {
                key: "waivers",
                state: "review",
                detail: "Waiver claim requires a bid",
              },
            ],
            incoming: {
              name: "Test center",
              games: 2,
              from_date: "2026-11-01",
              through_date: "2026-11-03",
              scoring_issues: [],
              schedule: [],
            },
            outgoing: {
              name: "Test roster center",
              games: 1,
              from_date: "2026-11-02",
              through_date: "2026-11-02",
              scoring_issues: [],
              schedule: [],
            },
            categories: [
              {
                key: "FG%",
                unit: "percent",
                direction: "higher",
                gained: 60,
                lost: 50,
                change: null,
                roster_before: 79.4,
                roster_after: 78.18,
                roster_change: -1.22,
              },
            ],
          },
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(
    <AddDropComparison
      team={team}
      snapshotId="test-snapshot"
      roster={roster}
    />,
  );
  await user.click(
    screen.getByRole("button", { name: "Check available players" }),
  );
  const incoming = await screen.findByRole("combobox", {
    name: "Player to add",
  });
  const outgoing = screen.getByRole("combobox", { name: "Player to drop" });
  expect(
    within(outgoing).queryByRole("option", { name: /Injured center/ }),
  ).toBeNull();
  await user.selectOptions(incoming, "add");
  await user.selectOptions(outgoing, "drop");
  await user.click(screen.getByRole("button", { name: "Compare move" }));
  expect(
    await screen.findByRole("heading", { name: "Historical comparison" }),
  ).toBeVisible();
  expect(screen.getByText("Waiver claim requires a bid")).toBeVisible();
  expect(screen.getByText("Personal priority")).toBeVisible();
  expect(screen.getByText("-1.22 pp")).toBeVisible();
  expect(fetcher.mock.calls[1][0]).toContain(
    "snapshot_id=test-snapshot&add_id=add&drop_id=drop&availability_offset=0",
  );
});

const validMove = {
  settings_version: 2,
  season: 2026,
  league_size: 12,
  scoring_format: "categories",
  availability: "available",
  availability_observed_at: "2026-12-26T16:00:00Z",
  drop_slot: "C",
  incoming_eligibility: ["C"],
  checks: [
    {
      key: "slot",
      state: "verified",
      detail: "One-for-one replacement fits C",
    },
  ],
  incoming: {
    name: "Test center",
    games: 2,
    from_date: "2026-11-01",
    through_date: "2026-11-03",
    scoring_issues: [],
    schedule: [],
  },
  outgoing: {
    name: "Test roster center",
    games: 1,
    from_date: "2026-11-02",
    through_date: "2026-11-02",
    scoring_issues: [],
    schedule: [],
  },
  categories: [],
};

it("previews a selected pair with roster percentages and clears it on a failed recheck", async () => {
  localStorage.setItem("rosteriq.categoryPriorities.test-team", '["FG%"]');
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json({
        ...validMove,
        categories: [
          {
            key: "FG%",
            direction: "higher",
            unit: "percent",
            gained: 60,
            lost: 50,
            change: null,
            roster_before: 48,
            roster_after: 48.6,
            roster_change: 0.6,
          },
        ],
        slot_moves: [{ player: "Test center", from_slot: null, to_slot: "C" }],
      }),
    )
    .mockResolvedValueOnce(
      Response.json({ detail: "Roster changed" }, { status: 409 }),
    );
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(
    <SelectedMovePreview
      managedId={team.id}
      snapshotId="demo"
      offset={0}
      from=""
      through="2026-11-12"
      roster={[{ id: "drop", name: "Test roster center" }]}
      pickups={[
        { id: "add", name: "Test center" },
        { id: "other", name: "Other player" },
      ]}
    />,
  );
  expect(fetcher).not.toHaveBeenCalled();
  await user.click(
    screen.getByRole("button", { name: /Preview adding Test center/ }),
  );
  expect(await screen.findByText("0.6 pp")).toBeVisible();
  expect(
    screen.getByRole("region", { name: "Historical team fit" }),
  ).toHaveTextContent("Better fit for your priorities · Test center");
  expect(screen.getByText("Personal priority")).toBeVisible();
  expect(screen.getByText("Place Test center at C")).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: /Preview adding Other player/ }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("Roster changed");
  expect(screen.queryByText("0.6 pp")).toBeNull();
  expect(
    screen.queryByRole("region", { name: "Historical team fit" }),
  ).toBeNull();
});

async function selectMove() {
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: "Check available players" }),
  );
  await user.selectOptions(
    await screen.findByRole("combobox", { name: "Player to add" }),
    "add",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Player to drop" }),
    "drop",
  );
  await user.click(screen.getByRole("button", { name: "Compare move" }));
  return user;
}

function providerPage() {
  return {
    provider_status: "checked",
    next_offset: null,
    entries: [{ asset_id: "add", name: "Test center", status: "available" }],
  };
}

it("revalidates once per save and records a browser-only outcome for the saved plan", async () => {
  const fetcher = vi.fn(async (path: string, options?: RequestInit) => {
    expect(options?.method).toBe("GET");
    return Response.json(
      path.includes("/research-context") ? providerPage() : validMove,
    );
  });
  vi.stubGlobal("fetch", fetcher);
  const first = render(
    <AddDropComparison
      team={team}
      snapshotId="test-snapshot"
      roster={roster}
    />,
  );
  const user = await selectMove();
  const handoff = screen.getByRole("region", { name: "Manual handoff" });
  expect(await within(handoff).findByText("Example account")).toBeVisible();
  expect(within(handoff).getByText("Example league · 2026–27")).toBeVisible();
  expect(
    within(handoff).getByRole("link", { name: "Open Yahoo Fantasy" }),
  ).toHaveAttribute("href", "https://basketball.fantasysports.yahoo.com/");
  const save = within(handoff).getByRole("button", {
    name: "Save manual plan",
  });
  await user.click(save);
  expect(
    await screen.findByText("Manual plan saved in this browser."),
  ).toBeVisible();
  await user.click(save);
  expect(await screen.findByText("Saved manual plans (1)")).toBeVisible();
  expect(
    fetcher.mock.calls.filter(([path]) =>
      path.includes("/add-drop-comparison?"),
    ),
  ).toHaveLength(3);
  const requestCount = fetcher.mock.calls.length;
  await user.click(screen.getByText("Saved manual plans (1)"));
  await user.click(screen.getByText(/for .* · No outcome recorded/));
  await user.selectOptions(
    screen.getByLabelText("Outcome in fantasy app"),
    "pending",
  );
  await user.click(screen.getByRole("button", { name: "Save outcome" }));
  expect(screen.getByText(/Pending \(self-reported\)/)).toBeVisible();
  await user.selectOptions(
    screen.getByLabelText("Outcome in fantasy app"),
    "completed",
  );
  await user.click(screen.getByRole("button", { name: "Save outcome" }));
  expect(screen.getByText(/Completed \(self-reported\)/)).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(requestCount);
  first.unmount();

  const another = render(
    <AddDropComparison
      team={{ ...team, id: "other-team" }}
      snapshotId="test-snapshot"
      roster={roster}
    />,
  );
  expect(screen.queryByText(/Saved manual plans/)).toBeNull();
  another.unmount();
  render(
    <AddDropComparison
      team={team}
      snapshotId="next-snapshot"
      roster={roster}
    />,
  );
  await user.click(screen.getByText("Saved manual plans (1)"));
  await user.click(screen.getByText(/Completed \(self-reported\)/));
  expect(
    screen.getByText("Based on an earlier roster snapshot."),
  ).toBeVisible();
  await user.selectOptions(screen.getByLabelText("Outcome in fantasy app"), "");
  await user.click(screen.getByRole("button", { name: "Clear outcome" }));
  expect(screen.getByText(/for .* · No outcome recorded/)).toBeVisible();
});

it("requires review again if provider status changes during the save check", async () => {
  let comparisons = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path.includes("/research-context"))
        return Response.json(providerPage());
      comparisons += 1;
      return Response.json({
        ...validMove,
        availability: comparisons === 1 ? "available" : "waivers",
      });
    }),
  );
  render(
    <AddDropComparison
      team={team}
      snapshotId="test-snapshot"
      roster={roster}
    />,
  );
  const user = await selectMove();
  const save = await screen.findByRole("button", { name: "Save manual plan" });
  await user.click(save);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "League evidence changed",
  );
  expect(screen.queryByText(/Saved manual plans/)).toBeNull();
  expect(
    within(screen.getByRole("region", { name: "Manual handoff" })).getByText(
      "Waiver claim",
    ),
  ).toBeVisible();
});

it("drops the savable preview when the roster snapshot becomes stale", async () => {
  let comparisons = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path.includes("/research-context"))
        return Response.json(providerPage());
      comparisons += 1;
      return comparisons === 1
        ? Response.json(validMove)
        : Response.json(
            { detail: "The current roster changed. Reload My Teams." },
            { status: 409 },
          );
    }),
  );
  render(
    <AddDropComparison
      team={team}
      snapshotId="test-snapshot"
      roster={roster}
    />,
  );
  const user = await selectMove();
  await user.click(
    await screen.findByRole("button", { name: "Save manual plan" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("Reload My Teams");
  expect(screen.queryByRole("button", { name: "Save manual plan" })).toBeNull();
  expect(screen.queryByText(/Saved manual plans/)).toBeNull();
});
