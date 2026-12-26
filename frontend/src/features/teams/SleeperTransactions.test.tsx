import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import SleeperTransactions from "./SleeperTransactions";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows reported statuses and own assets, then clears results when the week changes", async () => {
  const get = vi.fn(async (path: string, init?: RequestInit) => {
    expect(init?.method).toBe("GET");
    if (path.includes("week=12")) {
      return Response.json(
        { detail: "Sleeper rate limit reached" },
        { status: 429 },
      );
    }
    return Response.json({
      season: 2026,
      week: 11,
      observed_at: "2026-12-26T14:00:00Z",
      total: 1,
      offset: 0,
      next_offset: null,
      items: [
        {
          transaction_id: "test",
          kind: "waiver",
          status: "failed",
          created_at: null,
          updated_at: null,
          waiver_bid: 0,
          adds: [{ provider_player_id: "123", name: "Test player" }],
          drops: [{ provider_player_id: "456", name: null }],
          draft_picks: [],
          budget_transfers: [],
        },
      ],
    });
  });
  vi.stubGlobal("fetch", get);
  render(<SleeperTransactions managedId="managed" />);
  const user = userEvent.setup();
  const week = screen.getByRole("combobox", { name: "Transaction week" });
  const load = screen.getByRole("button", { name: "Load transactions" });
  expect(load).toBeDisabled();
  await user.selectOptions(week, "11");
  await user.click(load);
  const table = await screen.findByRole("table", {
    name: "Observed Sleeper transactions",
  });
  expect(within(table).getByText("Failed")).toBeVisible();
  expect(within(table).getByText("Test player")).toBeVisible();
  expect(within(table).getByText("Sleeper ID 456")).toBeVisible();
  expect(within(table).getByText("Bid 0 FAAB")).toBeVisible();
  expect(get.mock.calls[0][0]).toContain(
    "/sleeper/managed-teams/managed/transactions?week=11",
  );
  await user.selectOptions(week, "12");
  expect(screen.queryByRole("table")).toBeNull();
  await user.click(load);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Sleeper rate limit reached",
  );
  expect(load).toBeEnabled();
});
