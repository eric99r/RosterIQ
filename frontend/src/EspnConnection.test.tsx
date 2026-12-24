import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { EspnPanel } from "./EspnConnection";
import { LeagueAvailability } from "./LeagueAvailability";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("discovers the public team's other league and preserves the private-access state", async () => {
  const applied = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, options?: RequestInit) => {
      if (url.endsWith("/status"))
        return Response.json({ private_configured: false });
      if (url.endsWith("/espn/teams"))
        return Response.json({
          league_name: "Example NFL",
          size: 10,
          season: 2026,
          teams: [{ team_id: "1", name: "Example manager" }],
        });
      if (url.endsWith("/account-teams"))
        return Response.json({
          teams: [
            {
              league_id: "900",
              team_id: "1",
              name: "Example manager",
              league_name: "Example NFL",
              season: 2026,
              size: 10,
              access: "available",
              error: null,
            },
            {
              league_id: "901",
              team_id: "2",
              name: "Private team",
              league_name: "Private league",
              season: 2026,
              size: null,
              access: "authentication_required",
              error: "ESPN denied public access",
            },
          ],
        });
      if (url.endsWith("/preview"))
        return Response.json({
          teams: 10,
          entries: 158,
          unresolved: 0,
          roster_period: 16,
          missing_settings: [],
        });
      if (url.endsWith("/sync")) {
        expect(JSON.parse(String(options?.body))).toMatchObject({
          league_id: "900",
          team_id: "1",
          mode: "public",
        });
        return Response.json({ managed_team_id: "espn-team" });
      }
      return new Response("{}", { status: 404 });
    }),
  );
  const user = userEvent.setup();
  render(<EspnPanel onApplied={applied} onClose={vi.fn()} />);
  await user.type(screen.getByLabelText("ESPN league ID"), "900");
  await user.click(screen.getByRole("button", { name: "Find ESPN league" }));
  await user.click(
    await screen.findByRole("button", { name: "Find my other ESPN leagues" }),
  );
  expect(
    await screen.findByText(
      /Private team · Private league — ESPN denied public access/,
    ),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Preview ESPN roster" }));
  expect(await screen.findByText("158")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Connect & sync ESPN" }));
  expect(applied).toHaveBeenCalledWith("espn-team");
  expect(await screen.findByText(/Select another team/)).toBeVisible();
  await user.selectOptions(screen.getByLabelText("ESPN access"), "private");
  expect(
    screen.getByRole("button", { name: "Find my ESPN teams" }),
  ).toBeDisabled();
});

it("uses the signed-in account to find multiple teams without league IDs", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, options?: RequestInit) => {
      if (url.endsWith("/status"))
        return Response.json({ private_configured: true });
      expect(url).toContain("/espn/account-teams");
      expect(JSON.parse(String(options?.body))).toMatchObject({
        mode: "private",
      });
      return Response.json({
        teams: [
          {
            league_id: "900",
            team_id: "1",
            name: "Example team 1",
            league_name: "League 1",
            season: 2026,
            access: "available",
          },
          {
            league_id: "901",
            team_id: "2",
            name: "Example team 2",
            league_name: "League 2",
            season: 2026,
            access: "available",
          },
        ],
      });
    }),
  );
  const user = userEvent.setup();
  render(<EspnPanel onApplied={vi.fn()} onClose={vi.fn()} />);
  await user.selectOptions(screen.getByLabelText("ESPN access"), "private");
  await user.click(
    await screen.findByRole("button", { name: "Find my ESPN teams" }),
  );
  expect(
    await screen.findByRole("option", { name: "Example team 2 · League 2" }),
  ).toBeVisible();
});

it("loads the ESPN league-scoped waiver pool", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      expect(url).toContain(
        "/espn/managed-teams/managed/availability?status=W&offset=0",
      );
      return Response.json({
        status: "waivers",
        offset: 0,
        next_offset: null,
        observed_at: "2026-12-23T12:00:00Z",
        items: [
          {
            provider_player_id: "-16012",
            name: "KC D/ST",
            eligible_positions: ["D/ST"],
            status: null,
          },
        ],
      });
    }),
  );
  const user = userEvent.setup();
  render(<LeagueAvailability managedId="managed" provider="espn" />);
  await user.selectOptions(screen.getByLabelText("Availability"), "W");
  await user.click(
    screen.getByRole("button", { name: "Load available players" }),
  );
  expect(await screen.findByText("KC D/ST")).toBeVisible();
});
