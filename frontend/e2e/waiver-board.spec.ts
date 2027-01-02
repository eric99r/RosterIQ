import { expect, test } from "@playwright/test";

test("NBA waiver swaps survive reload and stay tied to the saved roster", async ({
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
        { key: "yahoo:19 (TO)", direction: "lower" },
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
  let snapshotId = "snapshot";
  await page.route("**/managed-teams/demo/roster", (route) =>
    route.fulfill({
      json: {
        managed_team_id: "demo",
        snapshot: {
          id: snapshotId,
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
    categories: [
      {
        stat: "rebounds",
        added_rate: { value: 10, attempts: null },
        dropped_rate: { value: 4, attempts: null },
      },
      {
        stat: "turnovers",
        added_rate: { value: 4, attempts: null },
        dropped_rate: { value: 2, attempts: null },
      },
    ],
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
            priorities: new URL(route.request().url()).searchParams.getAll(
              "priority",
            ),
            priority_source: "saved",
            items: [
              {
                ...pickup,
                drop_id: "other-owned",
                drop_name: "Taylor Reed",
                categories: [
                  {
                    stat: "rebounds",
                    added_rate: { value: 5, attempts: null },
                    dropped_rate: { value: 4, attempts: null },
                  },
                  {
                    stat: "turnovers",
                    added_rate: { value: 1, attempts: null },
                    dropped_rate: { value: 5, attempts: null },
                  },
                ],
              },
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
  await page.addInitScript(() => {
    const key = "rosteriq.categoryPriorities.demo";
    if (localStorage.getItem(key) === null) {
      localStorage.setItem(key, '["REB","FG%","old"]');
    }
  });
  await page.goto("/#teams");
  const board = page.getByRole("region", { name: "NBA waiver wire" });
  await expect(board).toBeVisible();
  expect(reads).toHaveLength(0);
  const strategy = page.getByRole("region", { name: "NBA category strategy" });
  await strategy.getByRole("button", { name: "Rank waiver pickups" }).click();
  await expect(board).toBeFocused();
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
  await board
    .getByRole("button", { name: "Model swap in matchup planner" })
    .click();
  const planner = page.getByRole("region", { name: "NBA matchup planner" });
  await expect(planner).toBeFocused();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue("waiver");
  await expect(
    planner.getByRole("option", {
      name: "Add Cameron Brooks / Drop Avery Cole",
    }),
  ).toHaveJSProperty("selected", true);
  await planner.getByRole("button", { name: "Add upcoming matchup" }).click();
  const across = planner.getByRole("table", {
    name: "Same pickup across saved matchups",
  });
  await expect(
    across.getByRole("rowheader", { name: "Current matchup" }),
  ).toBeVisible();
  await expect(
    across.getByRole("rowheader", { name: "Upcoming matchup 1" }),
  ).toBeVisible();
  await planner.getByLabel("Matchup start").fill("2027-01-04");
  await planner.getByLabel("Matchup end").fill("2027-01-10");
  await planner.getByText("Estimate usable starts", { exact: true }).click();
  await planner
    .getByLabel("First usable date after waivers")
    .fill("2027-01-06");
  await page.route("**/managed-teams/demo/start-estimate?*", (route) =>
    route.fulfill({
      json: { status: "needs_evidence", checks: [], days: [] },
    }),
  );
  const estimate = page.waitForRequest(
    "**/managed-teams/demo/start-estimate?*",
  );
  await planner
    .getByRole("button", { name: "Check schedule and lineup fit" })
    .click();
  expect(
    Object.fromEntries(new URL((await estimate).url()).searchParams),
  ).toEqual({
    snapshot_id: "snapshot",
    add_id: "waiver",
    drop_id: "owned",
    availability_offset: "0",
    date_from: "2027-01-04",
    date_to: "2027-01-10",
    available_on: "2027-01-06",
  });
  await planner.getByText("Enter current scoreboard", { exact: true }).click();
  await planner.getByLabel("Current your team REB", { exact: true }).fill("0");
  await planner.getByLabel("Current opponent REB", { exact: true }).fill("0");
  await planner
    .getByText("Enter remaining production estimates", { exact: true })
    .click();
  await planner
    .getByLabel("Remaining your team REB", { exact: true })
    .fill("12");
  await planner
    .getByLabel("Remaining opponent REB", { exact: true })
    .fill("15");
  await planner.getByLabel("Usable starts for pickup").fill("1");
  await planner.getByLabel("Usable starts lost with drop").fill("1");
  await planner
    .getByRole("checkbox", { name: /I checked eligible slots/ })
    .check();
  const rebounds = planner
    .getByRole("table", { name: "Category margins and estimated outcomes" })
    .getByRole("rowheader", { name: "REB", exact: true })
    .locator("..");
  await expect(rebounds.getByRole("cell").last()).toContainText("18");
  await expect(rebounds.getByRole("cell").last()).toContainText("Could swing");
  await planner
    .getByText("What if the pickup starts fewer games?", { exact: true })
    .click();
  await expect(
    planner.getByLabel("Pickup starts in this scenario"),
  ).toHaveValue("0");
  await expect(
    planner.getByText("REB · Lead → Trail", { exact: true }),
  ).toBeVisible();
  await expect(planner.getByLabel("Usable starts for pickup")).toHaveValue("1");
  await expect(rebounds.getByRole("cell").last()).toContainText("18");
  await planner.getByLabel("Usable starts for pickup").fill("2");
  await expect(
    planner.getByLabel("Pickup starts in this scenario"),
  ).toHaveCount(0);
  await planner
    .getByRole("checkbox", { name: /I checked eligible slots/ })
    .check();
  await planner
    .getByText("What if the pickup starts fewer games?", { exact: true })
    .click();
  await expect(
    planner.getByLabel("Pickup starts in this scenario"),
  ).toHaveValue("1");
  await planner.getByLabel("Pickup starts in this scenario").fill("0");
  await expect(
    planner.getByText("REB · Lead → Trail", { exact: true }),
  ).toBeVisible();
  await expect(planner.getByLabel("Usable starts for pickup")).toHaveValue("2");
  await expect(rebounds.getByRole("cell").last()).toContainText("28");
  await planner.getByLabel("Usable starts for pickup").fill("1");
  await planner
    .getByRole("checkbox", { name: /I checked eligible slots/ })
    .check();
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
  await board.getByRole("button", { name: "Free agents", exact: true }).click();
  await board.getByText("Jordan Rivera", { exact: true }).click();
  await board
    .getByRole("button", { name: "Model swap in matchup planner" })
    .click();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue("waiver");
  await expect(planner.getByLabel("Usable starts for pickup")).toHaveValue("");
  const comparison = planner.getByRole("table", {
    name: "Projected pickup comparison",
  });
  await expect(
    comparison.getByRole("columnheader", {
      name: /Jordan Rivera.*Taylor Reed/,
    }),
  ).toBeVisible();
  await expect(
    comparison.getByRole("columnheader", {
      name: /Cameron Brooks.*Avery Cole/,
    }),
  ).toBeVisible();
  await planner.getByLabel("Usable starts for pickup").fill("1");
  await planner.getByLabel("Usable starts lost with drop").fill("1");
  await planner
    .getByRole("checkbox", { name: /I checked eligible slots/ })
    .check();
  await expect(
    comparison.getByRole("row", { name: /Upcoming matchup 1/ }),
  ).toContainText("Cameron Brooks by 1");
  await planner
    .getByRole("button", { name: "Edit starts for Cameron Brooks" })
    .click();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue(
    "previous-waiver",
  );
  await expect(
    planner.getByRole("checkbox", { name: /I checked eligible slots/ }),
  ).toBeChecked();
  await expect(rebounds.getByRole("cell").last()).toContainText("18");
  expect(
    await board.evaluate(
      (element) => element.scrollWidth <= element.clientWidth,
    ),
  ).toBe(true);
  await strategy.getByRole("button", { name: "Use all categories" }).click();
  await board.getByRole("button", { name: "Next", exact: true }).click();
  await expect(board.getByRole("status")).toContainText(
    "Could not verify availability",
  );
  await expect(board.getByText("Cameron Brooks", { exact: true })).toHaveCount(
    0,
  );
  expect(new URL(reads.at(-1)!).searchParams.getAll("priority")).toEqual([
    "REB",
    "FG%",
  ]);
  const priorReads = reads.length;
  await page.reload();
  await expect(
    comparison.getByRole("row", { name: /Upcoming matchup 1/ }),
  ).toContainText("Cameron Brooks by 1");
  expect(reads).toHaveLength(priorReads);

  snapshotId = "new-snapshot";
  await page.reload();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue("");
  await expect(comparison).toHaveCount(0);
  const matchupPicker = planner.locator("select").filter({
    has: page.locator("option").filter({ hasText: /^Upcoming matchup 1$/ }),
  });
  await matchupPicker.selectOption({ label: "Upcoming matchup 1" });
  await expect(planner.getByLabel("Matchup start")).toHaveValue("2027-01-04");
  await planner.getByText("Enter current scoreboard", { exact: true }).click();
  await planner.getByLabel("Current your team TO", { exact: true }).fill("0");
  await planner.getByLabel("Current opponent TO", { exact: true }).fill("0");
  await planner
    .getByText("Enter remaining production estimates", { exact: true })
    .click();
  await planner
    .getByLabel("Remaining your team TO", { exact: true })
    .fill("12");
  await planner.getByLabel("Remaining opponent TO", { exact: true }).fill("10");
  const targets = planner.getByRole("group", {
    name: "Find pickups for this matchup",
  });
  await expect(
    targets.getByRole("checkbox", { name: "REB · Trail by 3" }),
  ).toBeVisible();
  await expect(targets.getByRole("checkbox", { name: /FG%/ })).toHaveCount(0);
  const rank = targets.getByRole("button", {
    name: "Rank pickups for this matchup",
  });
  await expect(rank).toBeDisabled();
  await targets.getByRole("checkbox", { name: "TO · Trail by 2" }).check();
  const savedBefore = await page.evaluate(() =>
    localStorage.getItem("rosteriq.categoryPriorities.demo"),
  );
  await rank.click();
  await expect(board).toBeFocused();
  await expect(
    board.getByText("Matchup targets", { exact: true }),
  ).toBeVisible();
  expect(new URL(reads.at(-1)!).searchParams.getAll("priority")).toEqual([
    "yahoo:19 (TO)",
  ]);
  expect(
    await page.evaluate(() =>
      localStorage.getItem("rosteriq.categoryPriorities.demo"),
    ),
  ).toBe(savedBefore);
  await board.getByRole("button", { name: "Refresh matchup targets" }).click();
  await expect(
    board.getByText("Matchup targets", { exact: true }),
  ).toBeVisible();
  expect(new URL(reads.at(-1)!).searchParams.getAll("priority")).toEqual([
    "yahoo:19 (TO)",
  ]);
  await board.getByText("Jordan Rivera", { exact: true }).click();
  await board
    .getByRole("button", { name: "Model swap in matchup planner" })
    .click();
  const outcome = planner.getByRole("region", {
    name: "Waiver target outcomes",
  });
  await expect(outcome).toContainText(
    "TO · Trail (12) → Confirm usable starts",
  );
  await planner.getByLabel("Usable starts for pickup").fill("1");
  await planner.getByLabel("Usable starts lost with drop").fill("1");
  await planner
    .getByRole("checkbox", { name: /I checked eligible slots/ })
    .check();
  await expect(outcome).toContainText("TO · Trail (12) → Lead (8)");
  await expect(outcome).not.toContainText("REB");
  await board.getByRole("button", { name: "Rank from team strategy" }).click();
  await expect(
    board.getByText("Saved priorities", { exact: true }),
  ).toBeVisible();
  expect(new URL(reads.at(-1)!).searchParams.getAll("priority")).toEqual([
    "REB",
    "FG%",
    "yahoo:19 (TO)",
  ]);
  await board.getByText("Cameron Brooks", { exact: true }).click();
  await board
    .getByRole("button", { name: "Model swap in matchup planner" })
    .click();
  const upcomingEdge = comparison.getByRole("row", {
    name: /Upcoming matchup 1/,
  });
  const scope = planner.getByRole("group", { name: "Categories to compare" });
  await scope.getByRole("button", { name: "Waiver targets" }).click();
  await expect(upcomingEdge).toContainText("Needs shared category estimates");
  await comparison
    .getByRole("button", {
      name: "Edit Jordan Rivera starts for Current matchup",
    })
    .click();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue(
    "previous-waiver",
  );
  await expect(planner.getByLabel("Matchup start")).toBeFocused();
  await upcomingEdge
    .getByRole("button", {
      name: "Edit Cameron Brooks starts for Upcoming matchup 1",
    })
    .click();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue("waiver");
  await expect(planner.getByLabel("Matchup start")).toHaveValue("2027-01-04");
  await expect(planner.getByLabel("Usable starts for pickup")).toBeFocused();
  await planner.getByLabel("Usable starts for pickup").fill("1");
  await planner.getByLabel("Usable starts lost with drop").fill("1");
  await planner
    .getByRole("checkbox", { name: /I checked eligible slots/ })
    .check();
  await expect(upcomingEdge).toContainText(
    "Jordan Rivera by 1 · 1/1 categories",
  );
  await scope.getByRole("button", { name: "All categories" }).click();
  await expect(upcomingEdge).toContainText("Even · 2/9 categories");
  const missedStart = planner.getByLabel("Test one fewer start");
  await missedStart.selectOption({ label: "Cameron Brooks" });
  await expect(upcomingEdge.getByRole("cell").last()).toHaveText(
    "Jordan Rivera by 0.5 · 2/9 categories",
  );
  await expect(upcomingEdge).toContainText("Even · 2/9 categories");
  await expect(
    comparison.getByRole("row", { name: /Current matchup/ }),
  ).toContainText("No confirmed start to remove");
  await expect(planner.getByLabel("Usable starts for pickup")).toHaveValue("1");
  await scope.getByRole("button", { name: "Waiver targets" }).click();
  await expect(upcomingEdge.getByRole("cell").last()).toHaveText(
    "Jordan Rivera by 0.5 · 1/1 categories",
  );
  await page.reload();
  await matchupPicker.selectOption({ label: "Upcoming matchup 1" });
  await planner.getByLabel("Pickup to model").selectOption("previous-waiver");
  await expect(outcome).toContainText("TO · Trail (12) → Lead (8)");

  await planner
    .getByRole("button", { name: "Clear saved waiver swaps" })
    .click();
  await page.reload();
  await expect(planner.getByLabel("Pickup to model")).toHaveValue("");
  await expect(comparison).toHaveCount(0);
  await matchupPicker.selectOption({ label: "Upcoming matchup 1" });
  await expect(planner.getByLabel("Matchup start")).toHaveValue("2027-01-04");
});
