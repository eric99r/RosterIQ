import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import NflResearch from "./NflResearch";

let refreshed = false;
let refreshCode = 200;
const player = {
  gsis_id: "00-test",
  name: "Example Quarterback",
  team: "KC",
  position: "QB",
  logs: 1,
  stats: { passing_yards: 240, fantasy_points_ppr: 20.4 },
  opportunity_shares: {
    pass_attempt_share: {
      value: 50,
      numerator: 20,
      denominator: 40,
      valid_logs: 1,
      expected_logs: 1,
      complete: true,
    },
  },
  advanced_metrics: {
    passing_yards_per_attempt: {
      label: "Pass Y/A",
      unit: "yards",
      value: 12,
      numerator: 240,
      denominator: 20,
      sample_count: 1,
      expected_count: 1,
      minimum_count: 1,
      definition: "Passing yards / pass attempts",
      reason: null,
    },
  },
};

beforeEach(() => {
  refreshed = false;
  refreshCode = 200;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, options?: RequestInit) => {
      const url = new URL(input, "http://localhost");
      if (url.pathname.endsWith("/refresh")) {
        expect(options?.method).toBe("POST");
        expect(options?.headers).toMatchObject({ "X-RosterIQ-Refresh": "1" });
        if (refreshCode === 200) refreshed = true;
        return new Response(JSON.stringify({ game_logs: 1 }), {
          status: refreshCode,
        });
      }
      if (url.pathname.endsWith("/status"))
        return new Response(
          JSON.stringify({
            season: Number(url.searchParams.get("season") || 2026),
            supported_seasons: [2026, 2025],
            freshness: refreshed ? "fresh" : "unknown",
            latest_run: null,
            last_successful_run: refreshed
              ? {
                  ended_at: "2026-11-30T12:00:00Z",
                  fetched_at: "2026-11-30T11:59:00Z",
                }
              : null,
          }),
        );
      if (url.pathname.endsWith("/games"))
        return new Response(
          JSON.stringify({
            name: player.name,
            identity_status: "unresolved",
            items: [
              {
                game_id: "g1",
                week: 1,
                gameday: "2026-09-10",
                team: "KC",
                opponent: "BAL",
                home: false,
                stats: player.stats,
                team_opportunity: { attempts: 40, carries: 30, targets: 35 },
              },
            ],
          }),
        );
      return new Response(
        JSON.stringify({
          items: refreshed ? [player] : [],
          total: refreshed ? 1 : 0,
        }),
      );
    }),
  );
});

it("imports through POST and updates freshness, statistics, and player logs", async () => {
  const user = userEvent.setup();
  render(<NflResearch />);
  await screen.findByText("No statistics in this view yet.");
  expect(screen.getByText("Last successful refresh: Never")).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: /Force refresh NFL data/ }),
  );
  expect(
    await screen.findByText("Refresh complete. 1 game logs imported."),
  ).toBeVisible();
  expect(await screen.findByRole("cell", { name: "50" })).toBeVisible();
  await user.click(await screen.findByRole("button", { name: player.name }));
  const dialog = screen.getByRole("dialog", { name: "NFL game logs" });
  expect(await within(dialog).findByText("KC @ BAL")).toBeVisible();
  expect(within(dialog).getByRole("cell", { name: "40" })).toBeVisible();
  expect(within(dialog).getByText(/awaiting identity review/)).toBeVisible();
  expect(
    screen.queryByText("Last successful refresh: Never"),
  ).not.toBeInTheDocument();
  await user.click(
    within(dialog).getByRole("button", { name: "Close game logs" }),
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

it("keeps last-success timestamp and data after a failed refresh", async () => {
  refreshed = true;
  refreshCode = 503;
  const user = userEvent.setup();
  render(<NflResearch />);
  await screen.findByRole("button", { name: player.name });
  const original = screen.getByText(/Last successful refresh:/).textContent;
  const playerRequests = () =>
    vi
      .mocked(fetch)
      .mock.calls.filter(([url]) =>
        String(url).includes("/api/v1/nfl/players?"),
      ).length;
  const beforeRefresh = playerRequests();
  await user.click(
    screen.getByRole("button", { name: /Force refresh NFL data/ }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "previously imported data is still available",
  );
  await screen.findByRole("button", { name: player.name });
  expect(screen.getByText(/Last successful refresh:/).textContent).toBe(
    original,
  );
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: /Force refresh NFL data/ }),
    ).toBeEnabled(),
  );
  expect(playerRequests()).toBe(beforeRefresh);
});

it("filters the chosen season, phase and position, and sorts totals", async () => {
  refreshed = true;
  const user = userEvent.setup();
  render(<NflResearch />);
  await screen.findByRole("button", { name: player.name });
  await user.selectOptions(screen.getByLabelText("NFL season"), "2025");
  await user.selectOptions(screen.getByLabelText("Phase"), "POST");
  await user.selectOptions(screen.getByLabelText("Position"), "QB");
  await screen.findByRole("button", { name: player.name });
  await user.click(screen.getByRole("button", { name: "Pass YDS" }));
  await waitFor(() =>
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(
          ([url]) =>
            String(url).includes("season=2025&season_type=POST&position=QB") &&
            String(url).includes("sort=passing_yards"),
        ),
    ).toBe(true),
  );
});

it("explains refresh cooldowns without replacing the data", async () => {
  refreshCode = 429;
  const user = userEvent.setup();
  render(<NflResearch />);
  await screen.findByText("No statistics in this view yet.");
  await user.click(
    screen.getByRole("button", { name: /Force refresh NFL data/ }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("wait one minute");
});
