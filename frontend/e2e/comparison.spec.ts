import { expect, test } from "@playwright/test";

test("Discover carries NBA selections across searches and back from Compare", async ({
  page,
}) => {
  test.skip(process.env.REQUIRE_POPULATED !== "1", "Requires browser fixtures");
  await page.setViewportSize({ width: 320, height: 844 });
  await page.goto("/#discover");
  await page.getByRole("button", { name: "NBA", exact: true }).click();
  await page.getByLabel("Compare Sample Guard").check();
  const search = page.getByLabel("Search names or aliases");
  await search.fill("Forward");
  await expect(page.getByLabel("Compare Sample Guard")).toHaveCount(0);
  await page.getByLabel("Compare Sample Forward").check();
  const link = page.getByRole("link", { name: "Compare (2)" });
  await expect(link).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  const nav = page.getByRole("link", { name: "Compare players" });
  await expect(nav).toHaveAttribute("href", (await link.getAttribute("href"))!);
  await nav.click();
  const overview = page.getByRole("region", { name: "Historical comparison" });
  await expect(overview).toBeFocused();
  await expect(
    overview.getByRole("columnheader", { name: /Sample Guard/ }),
  ).toBeVisible();
  await expect(
    overview.getByRole("columnheader", { name: /Sample Forward/ }),
  ).toBeVisible();
  expect(page.url()).not.toContain("focus=");
  const leaders = page.getByRole("region", { name: "Stat leaders" });
  await expect(leaders.getByText("PTS", { exact: true })).toBeVisible();
  const points = overview.getByRole("row", { name: /^points / });
  await expect(points.getByRole("cell").first()).toContainText("Leads");
  await expect(points.getByRole("cell").last()).not.toContainText("Leads");
  await leaders.getByRole("button", { name: "Totals" }).click();
  await expect(page).toHaveURL(/basis=totals/);
  await expect(points.locator("strong").first()).toHaveText("164");
  await leaders.getByRole("button", { name: "Per game" }).click();
  await expect(points.locator("strong").first()).toHaveText("20.5 / game");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.goBack();
  await expect(search).toHaveValue("Forward");
  await expect(page.getByLabel("Compare Sample Forward")).toBeChecked();
  await page
    .getByRole("button", { name: "Remove Sample Guard from comparison" })
    .click();
  await expect(link).toHaveCount(0);
  await page.getByRole("button", { name: "NFL", exact: true }).click();
  await expect(
    page.getByRole("button", { name: /Remove Sample Forward/ }),
  ).toHaveCount(0);
});

test("Discover limits selections across pages and previews only a checked roster pair", async ({
  page,
}) => {
  test.skip(process.env.REQUIRE_POPULATED !== "1", "Requires browser fixtures");
  await page.goto("/#discover");
  const position = page.getByRole("combobox", { name: "Position" });
  await position.selectOption("D/ST");
  const choices = page.getByRole("checkbox", { name: /^Compare .* D\/ST/ });
  await choices.first().check();
  await page.getByRole("button", { name: "Next players" }).click();
  await expect(page.getByText(/21–32 of 32/)).toBeVisible();
  for (let i = 0; i < 3; i++) await choices.nth(i).check();
  await expect(choices.nth(3)).toBeDisabled();
  await choices.nth(2).uncheck();
  await choices.nth(1).uncheck();
  await page.getByRole("link", { name: "Compare (2)" }).click();
  await expect(
    page.getByRole("region", { name: "Historical comparison" }),
  ).toBeFocused();
  await page.getByLabel("From date").fill("2026-09-01");
  await expect(page).toHaveURL(/date_from=2026-09-01/);
  const publicUrl = page.url();
  const params = new URLSearchParams(publicUrl.split("?")[1]);
  expect(params.get("asset_type")).toBe("TEAM_DEFENSE");
  const [drop, add] = params
    .getAll("selection")
    .map((id) => id.slice("athlete:".length));
  await page.route("**/profiles/managed-teams?*", (route) =>
    route.fulfill({
      json: {
        total: 2,
        items: ["espn", "sleeper"].map((platform) => ({
          id: platform + "-team",
          team: { name: "Test team" },
          league: {
            platform,
            sport: "NFL",
            season: Number(params.get("season")),
          },
        })),
      },
    }),
  );
  await page.route("**/managed-teams/*/research-context*", (route) => {
    const url = new URL(route.request().url());
    const offset = url.searchParams.get("availability_offset");
    const sleeper = url.pathname.includes("sleeper-team");
    return route.fulfill({
      json: {
        snapshot_id: "private-snapshot",
        freshness: "fresh",
        coverage: "complete_league",
        settings_version: 1,
        scoring_format: "points",
        missing_settings: [],
        provider_status: sleeper
          ? "unsupported"
          : offset === null
            ? "unchecked"
            : "checked",
        next_offset: offset === "0" ? 25 : null,
        entries: [
          {
            asset_id: drop,
            asset_type: "TEAM_DEFENSE",
            status: "owned",
            on_my_team: true,
          },
          ...(offset === "25"
            ? [
                {
                  asset_id: add,
                  asset_type: "TEAM_DEFENSE",
                  status: "waivers",
                  on_my_team: false,
                },
              ]
            : []),
        ],
      },
    });
  });
  await page.route(
    "**/managed-teams/espn-team/add-drop-comparison?*",
    (route) =>
      route.fulfill({
        json: {
          season: 2026,
          settings_version: 1,
          checks: [
            { key: "slot", state: "blocked", detail: "No eligible slot" },
          ],
        },
      }),
  );
  await page.getByRole("button", { name: "Use my league" }).click();
  const team = page.getByLabel("Active league team");
  await team.selectOption("espn-team");
  await expect(page.getByText("On my team")).toBeVisible();
  await page
    .getByRole("button", { name: "Check provider availability" })
    .click();
  const preview = page.getByRole("button", { name: /Preview adding/ });
  await expect(page.getByText(/To preview a move/)).toBeVisible();
  await expect(preview).toHaveCount(0);
  await page.getByRole("button", { name: "Next provider page" }).click();
  await expect(page.getByText("Waivers", { exact: true })).toBeVisible();
  const request = page.waitForRequest(
    "**/managed-teams/espn-team/add-drop-comparison?*",
  );
  await preview.click();
  const read = await request;
  expect(read.method()).toBe("GET");
  expect(Object.fromEntries(new URL(read.url()).searchParams)).toEqual({
    add_id: add,
    drop_id: drop,
    snapshot_id: "private-snapshot",
    availability_offset: "25",
    date_from: "2026-09-01",
  });
  await expect(page.getByText(/No eligible slot/)).toBeVisible();
  expect(page.url()).toBe(publicUrl);
  await team.selectOption("sleeper-team");
  await expect(
    page.getByText(/Sleeper provides roster ownership/),
  ).toBeVisible();
  await expect(preview).toHaveCount(0);
  await expect(page.getByText(/No eligible slot/)).toHaveCount(0);
  await page.goBack();
  await expect(choices.first()).toBeChecked();
  await position.selectOption("QB");
  await expect(page.getByRole("link", { name: "Compare (2)" })).toHaveCount(0);
});

test("compare imported defenses and reopen the shared URL", async ({
  page,
  request,
}) => {
  const response = await request.get(
    "/api/v1/discovery/players?sport=NFL&asset_type=TEAM_DEFENSE&limit=2",
  );
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#compare");
  await expect(
    page.getByRole("heading", { name: "Compare players" }),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Asset type" })
    .selectOption("TEAM_DEFENSE");
  if (data.total < 2) {
    await expect(
      page.getByText("Add at least two selections to compare."),
    ).toBeVisible();
    return;
  }
  for (const item of data.items) {
    await page
      .getByRole("button", { name: `Add ${item.name} to comparison` })
      .click();
  }
  const table = page.getByRole("table", { name: "Side-by-side statistics" });
  for (const item of data.items) {
    await expect(
      table.getByRole("columnheader", { name: new RegExp(item.name) }),
    ).toBeVisible();
  }
  await expect(
    table.getByRole("rowheader", { name: "sacks", exact: true }),
  ).toBeVisible();
  const totals = page.getByRole("button", { name: "Totals", exact: true });
  await totals.click();
  await expect(page).toHaveURL(/basis=totals/);
  const link = page.url();
  await page.reload();
  await expect(totals).toHaveAttribute("aria-pressed", "true");
  await expect(
    table.getByRole("rowheader", { name: "sacks", exact: true }),
  ).toBeVisible();
  expect(page.url()).toBe(link);
  await page.setViewportSize({ width: 320, height: 844 });
  await page.getByRole("button", { name: "View comparison (2)" }).click();
  const results = page.getByRole("region", { name: "Comparison results" });
  await expect(results).toBeFocused();
  const columns = await results.evaluate((container) => {
    const headers = Array.from(container.querySelectorAll("thead th"));
    return headers.map((header) => header.getBoundingClientRect().width);
  });
  expect(columns).toHaveLength(3);
  expect(columns[0]).toBeLessThanOrEqual(110);
  expect(Math.min(...columns.slice(1))).toBeGreaterThanOrEqual(90);
  await results.evaluate((container) => {
    container.scrollTop = container.scrollHeight;
  });
  await expect(
    table.getByRole("columnheader", { name: "Metric" }),
  ).toBeInViewport();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});

test("NBA comparison shares season and dates between player selections", async ({
  page,
  request,
}) => {
  const response = await request.get(
    "/api/v1/discovery/players?sport=NBA&limit=2",
  );
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  if (process.env.REQUIRE_POPULATED === "1")
    expect(data.total).toBeGreaterThanOrEqual(2);
  test.skip(data.total < 2, "Requires imported NBA selections");
  const params = new URLSearchParams({
    sport: "NBA",
    season: "2026",
    date_from: "2026-10-01",
    date_to: "2026-12-01",
  });
  for (const row of data.items) params.append("selection", row.id);
  await page.goto("/#compare?" + params.toString());
  const table = page.getByRole("table", { name: "Side-by-side statistics" });
  await expect(
    table.getByRole("rowheader", { name: "points", exact: true }),
  ).toBeVisible();
  await expect(
    table.getByRole("rowheader", { name: "field goal pct", exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("From date")).toHaveValue("2026-10-01");
  await expect(page.getByLabel("Through date")).toHaveValue("2026-12-01");
  await page.getByLabel("From date").fill("2026-12-02");
  await expect(page.getByRole("alert")).toHaveText(
    "Start date must not follow end date.",
  );
});
