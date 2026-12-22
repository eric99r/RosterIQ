import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import Discovery from "./Discovery";

it("filters canonical discovery, resets pages, shows provenance and recovers from errors", async () => {
  let fail = false;
  const fetcher = vi.fn(async (input: string) => {
    if (fail) return new Response("{}", { status: 503 });
    const params = new URL(input, "http://localhost").searchParams;
    const empty = params.get("team") === "NONE";
    return new Response(
      JSON.stringify({
        total: empty ? 0 : 21,
        limit: 20,
        offset: Number(params.get("offset")),
        coverage: "Imported identities only",
        source_status: [],
        items: empty
          ? []
          : [
              {
                id: "identity:1",
                canonical_id: null,
                name: "Example Guard",
                sport: "NBA",
                resolution: "unresolved",
                aliases: ["Example Guard"],
                team: null,
                position: null,
                last_observed: null,
                season_stats: {
                  season: 2026,
                  logs: 4,
                  stats: { points: 68 },
                  averages: { points: 17 },
                  rates: {},
                },
                attributes_basis: "catalog; observation date unknown",
                sources: [
                  {
                    identity_id: "1",
                    provider: "espn:nba",
                    provider_player_id: "001",
                    provenance: "Exact source ID",
                    review_reason: "no_trusted_match",
                    research: null,
                  },
                ],
              },
            ],
      }),
    );
  });
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(<Discovery />);
  expect(
    await screen.findByRole("table", { name: "Discovered players" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Next players" }));
  await waitFor(() =>
    expect(fetcher.mock.calls.some(([url]) => url.includes("offset=20"))).toBe(
      true,
    ),
  );
  await screen.findByRole("button", { name: "Example Guard" });
  expect(fetcher.mock.calls[0][0]).toContain("current_only=true");
  expect(fetcher.mock.calls[0][0]).toContain("ranked_only=true");
  await user.click(screen.getByRole("button", { name: "NBA" }));
  expect(screen.queryByRole("option", { name: "QB" })).not.toBeInTheDocument();
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Position" }),
    "PG",
  );
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        ([url]) =>
          url.includes("offset=0") &&
          url.includes("sport=NBA") &&
          url.includes("position=PG"),
      ),
    ).toBe(true),
  );
  await user.click(
    await screen.findByRole("button", { name: "Example Guard" }),
  );
  expect(screen.getByRole("cell", { name: "17" })).toBeInTheDocument();
  expect(screen.getByRole("dialog")).toHaveTextContent(
    "Unresolved source identity",
  );
  expect(screen.getByRole("dialog")).toHaveTextContent("Exact source ID");
  await user.click(screen.getByRole("button", { name: "Close player" }));
  const team = screen.getByRole("combobox", {
    name: "Team abbreviation",
  }) as HTMLInputElement;
  expect(
    Array.from(team.list!.options).map((option) => option.value),
  ).toContain("BOS");
  await user.type(team, "none");
  expect(team).toHaveValue("NONE");
  expect(
    await screen.findByText("No players match these filters."),
  ).toBeVisible();
  fail = true;
  await user.click(screen.getByRole("button", { name: "Reload discovery" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not load");
  fail = false;
  await user.click(screen.getByRole("button", { name: "Retry discovery" }));
  expect(
    await screen.findByText("No players match these filters."),
  ).toBeVisible();
  vi.unstubAllGlobals();
});
