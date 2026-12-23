import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import PlayerDetails from "./PlayerDetails";

afterEach(() => vi.unstubAllGlobals());

it("opens ESPN game history through the shared statistical identity lookup", async () => {
  const fetcher = vi.fn(async (url: string) =>
    Response.json(
      url === "/api/v1/players/a"
        ? {
            id: "a",
            name: "Sample Forward",
            sport: "NBA",
            provider: "espn:nba",
            provider_player_id: "003",
          }
        : url === "/api/v1/players/a/research"
          ? { player: "003", status: "available" }
          : {
              name: "Sample Forward",
              items: [],
              summary: {
                logs: 1,
                stats: { fantasy_points: 24.2 },
                averages: { fantasy_points: 24.2 },
              },
            },
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  render(<PlayerDetails id="a" onClose={() => {}} />);
  expect(await screen.findByText("Fantasy points total")).toBeVisible();
  const paths = fetcher.mock.calls.map(([url]) => url.split("?")[0]);
  expect(paths).toEqual([
    "/api/v1/players/a",
    "/api/v1/players/a/research",
    "/api/v1/nba/players/003/games",
  ]);
});

it("puts receiving evidence ahead of unrelated rates for a linked tight end", async () => {
  vi.stubGlobal("fetch", async (url: string) => {
    if (url === "/api/v1/players/a")
      return Response.json({
        id: "a",
        name: "Example TE",
        sport: "NFL",
        position: "TE",
      });
    if (url === "/api/v1/players/a/research")
      return Response.json({ player: "00-test", status: "available" });
    return Response.json({
      name: "Example TE",
      position: "TE",
      items: [],
      summary: {
        logs: 10,
        stats: { fantasy_points_ppr: 36.5, targets: 20, receptions: 15 },
        averages: { fantasy_points_ppr: 3.65 },
        rates: {
          catch_pct: { value: 75, numerator: 15, denominator: 20 },
          field_goal_pct: { value: null, numerator: 0, denominator: 0 },
        },
      },
    });
  });
  render(<PlayerDetails id="a" onClose={() => {}} />);
  expect(await screen.findByText("3.65 per recorded game")).toBeVisible();
  expect(screen.getByText("Receptions total")).toBeVisible();
  expect(screen.getByText("75%")).toBeVisible();
  expect(screen.queryByText("field goal pct")).toBeNull();
});

it("distinguishes an NFL identity request failure from an unlinked player", async () => {
  vi.stubGlobal("fetch", async (url: string) =>
    url === "/api/v1/players/a"
      ? Response.json({ id: "a", name: "Example", sport: "NFL" })
      : new Response("{}", { status: 503 }),
  );
  render(<PlayerDetails id="a" onClose={() => {}} />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not check the player stats link",
  );
  expect(screen.queryByText(/No verified game-log/)).toBeNull();
});
