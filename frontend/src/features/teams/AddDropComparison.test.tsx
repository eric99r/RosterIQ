import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import AddDropComparison from "./AddDropComparison";

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("compares verified candidates with the chosen roster slot and shows personal priorities", async () => {
  localStorage.setItem("rosteriq.categoryPriorities.test-team", '["FG%"]');
  const fetcher = vi.fn(async (path: string) =>
    Response.json(
      path.includes("/research-context")
        ? {
            provider_status: "checked",
            next_offset: null,
            entries: [
              { asset_id: "add", name: "Test center", status: "waivers" },
            ],
          }
        : {
            settings_version: 2,
            season: 2026,
            league_size: 12,
            scoring_format: "categories",
            availability: "waivers",
            checks: [
              {
                key: "waivers",
                state: "review",
                detail: "Waiver claim requires a bid",
              },
            ],
            incoming: {
              name: "Test center",
              games: 2,
              from_date: "2026-11-01",
              through_date: "2026-11-03",
              scoring_issues: [],
              schedule: [],
            },
            outgoing: {
              name: "Test roster center",
              games: 1,
              from_date: "2026-11-02",
              through_date: "2026-11-02",
              scoring_issues: [],
              schedule: [],
            },
            categories: [
              {
                key: "FG%",
                unit: "percent",
                direction: "higher",
                gained: 60,
                lost: 50,
                change: null,
                roster_before: 79.4,
                roster_after: 78.18,
                roster_change: -1.22,
              },
            ],
          },
    ),
  );
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  render(
    <AddDropComparison
      managedId="test-team"
      snapshotId="test-snapshot"
      roster={[
        {
          canonical_id: "drop",
          name: "Test roster center",
          slot: "C",
          slot_kind: "starter",
        },
        {
          canonical_id: "injured",
          name: "Injured center",
          slot: "IL",
          slot_kind: "injured",
        },
      ]}
    />,
  );
  await user.click(
    screen.getByRole("button", { name: "Check available players" }),
  );
  const incoming = await screen.findByRole("combobox", {
    name: "Player to add",
  });
  const outgoing = screen.getByRole("combobox", { name: "Player to drop" });
  expect(
    within(outgoing).queryByRole("option", { name: /Injured center/ }),
  ).toBeNull();
  await user.selectOptions(incoming, "add");
  await user.selectOptions(outgoing, "drop");
  await user.click(screen.getByRole("button", { name: "Compare move" }));
  expect(
    await screen.findByRole("heading", { name: "Historical comparison" }),
  ).toBeVisible();
  expect(screen.getByText("Waiver claim requires a bid")).toBeVisible();
  expect(screen.getByText("Personal priority")).toBeVisible();
  expect(screen.getByText("-1.22 pp")).toBeVisible();
  expect(fetcher.mock.calls[1][0]).toContain(
    "snapshot_id=test-snapshot&add_id=add&drop_id=drop&availability_offset=0",
  );
});
