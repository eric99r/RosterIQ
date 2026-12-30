import { expect, test } from "@playwright/test";

test("NBA waiver dashboard filters, rechecks a swap and clears the old page on failure", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const settings = {
    version: 1,
    configuration_complete: true,
    missing_settings: [],
    settings: {
      league_size: 10,
      scoring_format: "categories",
      roster_slots: [],
      categories: [
        { key: "REB", direction: "higher" },
        { key: "FG%", direction: "higher" },
        { key: "TO", direction: "lower" },
      ],
    },
  };
  await page.route("**/profiles/managed-teams?*", (route) =>
    route.fulfill({
      json: {
        total: 1,
        items: [
          {
            id: "demo",
            team: { name: "Demo Hoops" },
            account: { platform: "yahoo" },
            league: {
              platform: "yahoo",
              sport: "NBA",
              name: "Sample League",
              season: 2026,
              current_settings: settings,
            },
          },
        ],
      },
    }),
  );
  await page.route("**/managed-teams/demo/roster", (route) =>
    route.fulfill({
      json: {
        managed_team_id: "demo",
        snapshot: {
          id: "snapshot",
          scope: "league",
          source: "manual",
          roster_count: 10,
          entry_count: 1,
          source_as_of: "2026-12-27T00:00:00Z",
          applied_at: "2026-12-27T00:00:00Z",
        },
        freshness: "fresh",
        ownership_coverage: "complete_league",
        settings_version: settings,
        entries: [],
      },
    }),
  );
  const pickup = {
    add_id: "available",
    add_name: "Jordan Rivera",
    drop_name: "Avery Cole",
    drop_id: "owned",
    availability: "available",
    positions: ["PF", "C"],
    add_games: 10,
    drop_games: 8,
    improved: ["REB", "FG%"],
    worsened: ["TO"],
    unknown: [],
    checks: [],
    slot_moves: [],
  };
  const reads: string[] = [];
  await page.route("**/managed-teams/demo/waiver-board?*", (route) => {
    reads.push(route.request().url());
    const second = reads.at(-1)?.includes("availability_offset=25");
    return route.fulfill({
      json: second
        ? { status: "unavailable" }
        : {
            status: "checked",
            observed_at: "2026-12-27T00:00:00Z",
            next_offset: 25,
            from_date: "2026-11-28",
            through_date: "2026-12-27",
            candidates: 12,
            needs: ["REB", "FG%"],
            priorities: ["REB", "FG%"],
            priority_source: "saved",
            items: [
              pickup,
              {
                ...pickup,
                add_id: "waiver",
                add_name: "Cameron Brooks",
                positions: ["C"],
                availability: "waivers",
                improved: ["REB"],
                checks: [
                  { key: "waivers", state: "review", detail: "Claim required" },
                ],
              },
            ],
          },
    });
  });
  await page.route("**/managed-teams/demo/add-drop-comparison?*", (route) =>
    route.fulfill({
      json: {
        season: 2026,
        settings_version: 1,
        checks: [
          { state: "blocked", key: "ownership", detail: "Already owned" },
        ],
      },
    }),
  );
  await page.addInitScript(() =>
    localStorage.setItem(
      "rosteriq.categoryPriorities.demo",
      '["REB","FG%","old"]',
    ),
  );
  await page.goto("/#teams");
  const board = page.getByRole("region", { name: "NBA waiver wire" });
  await expect(board).toBeVisible();
  expect(reads).toHaveLength(0);
  await board.getByRole("button", { name: "Rank pickups" }).click();
  await expect(board.getByText("Jordan Rivera", { exact: true })).toBeVisible();
  expect(new URL(reads[0]).searchParams.getAll("priority")).toEqual([
    "REB",
    "FG%",
  ]);
  await board.screenshot({ path: "test-results/waiver-mobile.png" });
  await board.getByRole("button", { name: "Waivers", exact: true }).click();
  await expect(board.getByText("Jordan Rivera", { exact: true })).toHaveCount(
    0,
  );
  await board.getByText("Cameron Brooks", { exact: true }).click();
  await expect(board.getByText("Claim required")).toBeVisible();
  const preview = page.waitForRequest(
    "**/managed-teams/demo/add-drop-comparison?*",
  );
  await board.getByRole("button", { name: /Preview adding/ }).click();
  const read = await preview;
  expect(read.method()).toBe("GET");
  expect(Object.fromEntries(new URL(read.url()).searchParams)).toEqual({
    snapshot_id: "snapshot",
    add_id: "waiver",
    drop_id: "owned",
    availability_offset: "0",
    date_from: "2026-11-28",
    date_to: "2026-12-27",
  });
  await expect(board.getByText(/Already owned/)).toBeVisible();
  expect(
    await board.evaluate(
      (element) => element.scrollWidth <= element.clientWidth,
    ),
  ).toBe(true);
  await board.getByRole("button", { name: "Next", exact: true }).click();
  await expect(board.getByRole("status")).toContainText(
    "Could not verify availability",
  );
  await expect(board.getByText("Cameron Brooks", { exact: true })).toHaveCount(
    0,
  );
});
