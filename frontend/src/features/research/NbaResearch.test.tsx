import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import NbaResearch from "./NbaResearch";

it("passes historical filters, displays game logs, and retains refresh failure feedback", async () => {
  const summary = {
    espn_id: "001",
    name: "Sample Guard",
    team: "BOS",
    position: "PG",
    logs: 2,
    stats: { points: 10 },
    averages: { points: 5 },
    rates: {},
    advanced_metrics: {
      effective_fg_pct: {
        label: "eFG%",
        unit: "%",
        value: 60,
        numerator: 12,
        denominator: 20,
        sample_count: 2,
        expected_count: 2,
        minimum_count: 1,
        definition: "Weighted shooting efficiency",
        reason: null,
      },
    },
    period_start: "2026-10-20",
    period_end: "2026-10-22",
    short_sample: true,
  };
  const fetcher = vi.fn(async (input: string, options?: RequestInit) => {
    const url = new URL(input, "http://localhost");
    if (url.pathname.endsWith("/refresh")) {
      expect(options?.headers).toMatchObject({ "X-RosterIQ-Refresh": "1" });
      return new Response("{}", { status: 503 });
    }
    if (url.pathname.endsWith("/status"))
      return new Response(
        JSON.stringify({
          season: 2026,
          latest_game_day: "2026-11-03",
          supported_seasons: [2026, 2025, 2024, 2023],
          last_successful_run: null,
          latest_run: null,
        }),
      );
    if (url.pathname.endsWith("/games"))
      return new Response(
        JSON.stringify({
          name: summary.name,
          summary,
          items: [
            {
              game_id: "1",
              gameday: "2026-10-24",
              team: "BOS",
              opponent: "NY",
              did_not_play: true,
              reason: "Rest",
              starter: false,
              stats: {},
            },
          ],
        }),
      );
    return new Response(JSON.stringify({ items: [summary], total: 1 }));
  });
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(<NbaResearch />);
  await screen.findByRole("button", { name: "Sample Guard" });
  expect(
    fetcher.mock.calls.some(([path]) => path.includes("sort=fantasy_points")),
  ).toBe(true);
  await user.selectOptions(screen.getByLabelText("Quick dates"), "7");
  expect(screen.getByLabelText("From date")).toHaveValue("2026-10-28");
  expect(screen.getByLabelText("Through date")).toHaveValue("2026-11-03");
  await user.click(screen.getByRole("button", { name: "Clear dates" }));
  expect(screen.getByLabelText("From date")).toHaveValue("");
  await user.selectOptions(screen.getByLabelText("Position"), "PF");
  await user.selectOptions(screen.getByLabelText("Statistics"), "advanced");
  expect(await screen.findByText("60%")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "eFG%" }));
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        ([url]) =>
          url.includes("sort=effective_fg_pct") && url.includes("position=PF"),
      ),
    ).toBe(true),
  );
  await user.selectOptions(screen.getByLabelText("Season"), "2023");
  await user.selectOptions(screen.getByLabelText("Window"), "last3");
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        ([url]) => url.includes("season=2023") && url.includes("window=last3"),
      ),
    ).toBe(true),
  );
  await user.click(await screen.findByRole("button", { name: "Sample Guard" }));
  await screen.findByText("DNP: Rest");
  await user.click(screen.getByRole("button", { name: "Close game logs" }));
  await user.click(screen.getByRole("button", { name: "Force refresh" }));
  await screen.findByText("Refresh failed. Previous data is retained.");
  await screen.findByRole("button", { name: "Sample Guard" });
  expect(
    screen.getByText("Refresh failed. Previous data is retained."),
  ).toBeVisible();
});
