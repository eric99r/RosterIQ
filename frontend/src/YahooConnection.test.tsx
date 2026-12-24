import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { YahooPanel } from "./YahooConnection";
import { LeagueAvailability } from "./LeagueAvailability";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const connection = {
  account_id: "test-account",
  display_name: "Example",
  status: "connected",
};
const status = { configured: true, connections: [connection] };

it("discovers and previews the authorized Yahoo team before connecting", async () => {
  const applied = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, options?: RequestInit) => {
      if (url.endsWith("/status")) return Response.json(status);
      if (url.endsWith("/teams"))
        return Response.json([
          {
            league_key: "460.l.42",
            team_key: "460.l.42.t.1",
            league_name: "Example league",
            team_name: "Example team",
            season: 2024,
            size: 12,
          },
        ]);
      if (url.endsWith("/preview"))
        return Response.json({
          roster_date: "2025-04-13",
          entries: 180,
          teams: 12,
          unresolved: 4,
          missing_settings: [],
        });
      if (url.endsWith("/sync")) {
        expect(JSON.parse(String(options?.body))).toMatchObject({
          account_id: "test-account",
          team_key: "460.l.42.t.1",
        });
        return Response.json({ managed_team_id: "my-yahoo-team" });
      }
      return new Response("{}", { status: 404 });
    }),
  );
  const user = userEvent.setup();
  render(
    <YahooPanel
      onApplied={applied}
      onClose={vi.fn()}
      callbackResult="connected"
    />,
  );
  await user.click(
    await screen.findByRole("button", { name: "Find Yahoo teams" }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Preview Yahoo roster" }),
  );
  expect(await screen.findByText("180")).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Connect & sync Yahoo" }),
  );
  expect(applied).toHaveBeenCalledWith("my-yahoo-team");
});

it("makes approval requirements explicit and reconnects expired access", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ configured: false, connections: [] })),
  );
  render(
    <YahooPanel onApplied={vi.fn()} onClose={vi.fn()} callbackResult="" />,
  );
  expect(
    await screen.findByText(/approved Yahoo Fantasy Sports app/),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Authorize Yahoo account" }),
  ).toBeDisabled();
  cleanup();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      Response.json({
        configured: true,
        connections: [{ ...connection, status: "reconnect_required" }],
      }),
    ),
  );
  render(
    <YahooPanel onApplied={vi.fn()} onClose={vi.fn()} callbackResult="" />,
  );
  expect(
    await screen.findByRole("button", { name: "Reconnect Yahoo" }),
  ).toBeEnabled();
  expect(screen.getByText(/Your saved roster remains available/)).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Find Yahoo teams" }),
  ).not.toBeInTheDocument();
});

it("uses league-scoped provider availability and displays failures", async () => {
  let fail = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      expect(url).toContain("/yahoo/managed-teams/managed/availability");
      return fail
        ? Response.json(
            { detail: "Reconnect your Yahoo account" },
            { status: 401 },
          )
        : Response.json({
            status: "free_agent",
            offset: 0,
            next_offset: null,
            observed_at: "2026-12-23T12:00:00Z",
            items: [
              {
                provider_player_id: "106",
                name: "Example player",
                eligible_positions: ["PG", "SG"],
                status: null,
              },
            ],
          });
    }),
  );
  const user = userEvent.setup();
  render(<LeagueAvailability managedId="managed" provider="yahoo" />);
  await user.click(
    screen.getByRole("button", { name: "Load available players" }),
  );
  expect(await screen.findByText("Example player")).toBeVisible();
  fail = true;
  await user.selectOptions(screen.getByLabelText("Availability"), "W");
  await user.click(
    screen.getByRole("button", { name: "Load available players" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Reconnect your Yahoo account",
  );
  expect(screen.queryByText("Example player")).not.toBeInTheDocument();
});
