import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import TradeSuggestions from "./TradeSuggestions";

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("lists coverage and shows why a read-only swap helps each roster", async () => {
  localStorage.setItem("rosteriq.categoryPriorities.demo", '["PTS"]');
  const request = vi.fn(async (path: string, init?: RequestInit) => {
    const url = new URL(path, "http://localhost");
    const partner = url.searchParams.get("partner_id");
    expect(url.pathname).toContain("/managed-teams/demo/trade-suggestions");
    expect(url.searchParams.get("snapshot_id")).toBe("saved");
    expect(url.searchParams.getAll("priority")).toEqual(["PTS"]);
    expect(init?.method).toBe("GET");
    return Response.json({
      status: "ready",
      partners: [
        {
          team_id: "open",
          name: "Assist Seekers",
          coverage: "ready",
          players: 12,
          resolved: 12,
        },
        {
          team_id: "empty",
          name: "No Roster",
          coverage: "unavailable",
          players: 0,
          resolved: 0,
        },
      ],
      priorities: ["PTS"],
      partner_priorities: ["AST"],
      partner_priority_source: "below_median",
      from_date: "2026-12-01",
      through_date: "2026-12-26",
      blocked: 2,
      incomplete: 1,
      one_sided: 4,
      total: partner ? 1 : 0,
      items: partner
        ? [
            {
              manager: {
                sends: "Passing Guard",
                receives: "Scoring Guard",
                sends_games: 5,
                receives_games: 6,
                improved: ["PTS"],
                worsened: [],
                slot_moves: [
                  { player: "Scoring Guard", from_slot: null, to_slot: "PG" },
                ],
                categories: [
                  {
                    key: "PTS",
                    unit: "per_game",
                    direction: "higher",
                    before: 12,
                    after: 15,
                    before_players: 10,
                    after_players: 10,
                  },
                ],
              },
              partner: {
                sends: "Scoring Guard",
                receives: "Passing Guard",
                sends_games: 6,
                receives_games: 5,
                improved: ["AST"],
                worsened: [],
                slot_moves: [],
                categories: [
                  {
                    key: "AST",
                    unit: "per_game",
                    direction: "higher",
                    before: 2,
                    after: 3,
                    before_players: 10,
                    after_players: 10,
                  },
                ],
              },
            },
          ]
        : [],
    });
  });
  vi.stubGlobal("fetch", request);
  const user = userEvent.setup();
  render(
    <TradeSuggestions
      managedId="demo"
      snapshotId="saved"
      platform="yahoo"
      categoryKeys={["PTS", "AST"]}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Find trade partners" }));
  const partner = await screen.findByLabelText("Trade partner");
  await user.selectOptions(partner, "empty");
  expect(
    screen.getByRole("button", { name: "Find one-for-one trades" }),
  ).toBeDisabled();
  await user.selectOptions(partner, "open");
  await user.click(
    screen.getByRole("button", { name: "Find one-for-one trades" }),
  );
  await user.click(
    await screen.findByText("Send Passing Guard for Scoring Guard"),
  );
  expect(
    within(screen.getByRole("region", { name: "Your roster" })).getByText(
      "Priority gains PTS",
    ),
  ).toBeVisible();
  expect(
    within(screen.getByRole("region", { name: "Assist Seekers" })).getByText(
      "Priority gains AST",
    ),
  ).toBeVisible();
  expect(
    screen.getByRole("link", { name: "Open Yahoo Fantasy" }),
  ).toHaveAttribute("href", "https://basketball.fantasysports.yahoo.com/");
  expect(request).toHaveBeenCalledTimes(2);
});
