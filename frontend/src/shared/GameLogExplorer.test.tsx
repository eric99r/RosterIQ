import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import GameLogExplorer from "./GameLogExplorer";

it("paginates, resets filters, preserves summary scope, and retries failed reads", async () => {
  let fail = false;
  const fetcher = vi.fn(async (input: string) => {
    if (fail) return new Response("{}", { status: 503 });
    const params = new URL(input, "http://localhost").searchParams;
    const second = params.get("offset") === "10";
    return new Response(
      JSON.stringify({
        name: "Example Guard",
        total: params.get("opponent") ? 0 : 11,
        summary: {
          logs: 11,
          stats: { points: 110 },
          averages: { points: 10 },
          period_start: "2026-10-20",
          period_end: "2026-11-20",
        },
        items: params.get("opponent")
          ? []
          : [
              {
                game_id: second ? "older" : "newer",
                gameday: second ? "2026-10-20" : "2026-11-20",
                team: "BOS",
                opponent: "NY",
                participation: "played",
                game_status: "final",
                stats: { points: 0 },
              },
            ],
      }),
    );
  });
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(
    <GameLogExplorer sport="NBA" player="001" season={2026} phase="REG" />,
  );
  expect(
    await screen.findByText("2026-11-20", { selector: "td" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Next games" }));
  expect(
    await screen.findByText("2026-10-20", { selector: "td" }),
  ).toBeVisible();
  expect(screen.getByText("110")).toBeVisible();
  expect(screen.getByRole("button", { name: "Next games" })).toBeDisabled();
  await user.type(screen.getByLabelText("Opponent abbreviation"), "LA");
  expect(
    await screen.findByText("No recorded game logs match these filters."),
  ).toBeVisible();
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        ([url]) => url.includes("offset=0") && url.includes("opponent=LA"),
      ),
    ).toBe(true),
  );
  fail = true;
  await user.clear(screen.getByLabelText("Opponent abbreviation"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not load game logs",
  );
  fail = false;
  await user.click(screen.getByRole("button", { name: "Retry game logs" }));
  expect(
    await screen.findByRole("table", { name: "Game logs for Example Guard" }),
  ).toBeVisible();
  expect(
    screen.getByText(/Missing player rows do not prove a zero, DNP or bye/),
  ).toBeVisible();
  expect(screen.getByText(/DNPs are explicit source flags/)).toBeVisible();
  vi.unstubAllGlobals();
});
