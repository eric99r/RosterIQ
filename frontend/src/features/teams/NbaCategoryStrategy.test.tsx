import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import NbaCategoryStrategy from "./NbaCategoryStrategy";

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("shows position depth and only applies recommendations at the manager's request", async () => {
  localStorage.setItem("rosteriq.categoryPriorities.demo", '["PTS"]');
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      expect(path).toContain(
        "/managed-teams/demo/category-strategy?snapshot_id=roster",
      );
      expect(init?.method).toBe("GET");
      return Response.json({
        status: "analyzed",
        from_date: "2026-11-01",
        through_date: "2026-11-30",
        roster_players: 2,
        players: [
          {
            entry_id: "a",
            games: 4,
            categories: [
              { key: "PTS", unit: "total", value: 9, attempts: null },
            ],
          },
        ],
        categories: [
          {
            key: "PTS",
            unit: "total",
            team_value: 9,
            league_median: 12,
            contributors: 2,
            comparable_teams: 9,
            guidance: "needs_support",
          },
          {
            key: "TO",
            unit: "total",
            team_value: 1,
            league_median: 2,
            contributors: 2,
            comparable_teams: 9,
            guidance: "strength",
          },
        ],
      });
    }),
  );
  const user = userEvent.setup();
  const rank = vi.fn();
  render(
    <NbaCategoryStrategy
      managedId="demo"
      snapshotId="roster"
      onRankPickups={rank}
      categories={[
        { key: "PTS", direction: "higher" },
        { key: "TO", direction: "lower" },
      ]}
      slots={[
        { slot: "C", kind: "starter", count: 1, eligible_positions: ["C"] },
      ]}
      entries={[
        {
          id: "a",
          name: "Eligible Center",
          slot: "Util",
          slot_kind: "starter",
          eligible_positions: ["PF", "C"],
        },
        {
          id: "b",
          name: "Broad Forward",
          slot: "BN",
          slot_kind: "bench",
          eligible_positions: ["F"],
        },
        {
          id: "c",
          name: "Injured Center",
          slot: "IL",
          slot_kind: "injured",
          eligible_positions: ["C"],
        },
      ]}
    />,
  );
  const depth = within(
    screen.getByRole("region", { name: "NBA position depth" }),
  );
  await user.click(depth.getByRole("button", { name: "C 1" }));
  expect(depth.getByText("Eligible Center")).toBeVisible();
  expect(depth.queryByText("Injured Center")).toBeNull();
  expect(
    depth.getByText(/1 player lacks specific position eligibility/),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Analyze category fit" }),
  );
  const strengths = await screen.findByRole("button", {
    name: "Use roster strengths",
  });
  await user.click(depth.getByText("Eligible Center"));
  expect(depth.getByText("4 played games")).toBeVisible();
  expect(depth.getByText("9 per game")).toBeVisible();
  expect(screen.getByRole("checkbox", { name: /^PTS/ })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: /^TO/ })).not.toBeChecked();
  await user.click(strengths);
  expect(screen.getByRole("checkbox", { name: /^TO/ })).toBeChecked();
  expect(localStorage.getItem("rosteriq.categoryPriorities.demo")).toBe(
    '["TO"]',
  );
  await user.click(screen.getByRole("checkbox", { name: /^PTS/ }));
  expect(screen.getByRole("checkbox", { name: /^PTS/ })).toBeChecked();
  expect(localStorage.getItem("rosteriq.categoryPriorities.demo")).toBe(
    '["TO","PTS"]',
  );
  await user.click(
    screen.getByRole("button", { name: "Use categories needing support" }),
  );
  await user.click(screen.getByRole("button", { name: "Rank waiver pickups" }));
  expect(rank).toHaveBeenLastCalledWith(["PTS"]);
  await user.click(screen.getByRole("button", { name: "Use all categories" }));
  await user.click(screen.getByRole("button", { name: "Rank waiver pickups" }));
  expect(rank).toHaveBeenLastCalledWith(["PTS", "TO"]);
  await user.click(screen.getByRole("button", { name: "Clear priorities" }));
  await user.click(screen.getByRole("button", { name: "Rank waiver pickups" }));
  expect(rank).toHaveBeenLastCalledWith([]);
});
