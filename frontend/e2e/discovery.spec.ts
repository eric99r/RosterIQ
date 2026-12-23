import { expect, test } from "@playwright/test";

test("discovery filters live identities and fits a mobile viewport", async ({
  page,
}) => {
  // Assert against the response the page actually rendered, without issuing a second ranking query.
  const discoveryResponse = (filters: Record<string, string>) =>
    page
      .waitForResponse((response) => {
        const url = new URL(response.url());
        return (
          url.pathname === "/api/v1/discovery/players" &&
          Object.entries(filters).every(
            ([key, value]) => url.searchParams.get(key) === value,
          )
        );
      })
      .then(async (response) => {
        expect(response.ok()).toBeTruthy();
        return response.json();
      });
  const nflLoaded = discoveryResponse({
    sport: "NFL",
    ranked_only: "true",
    stat_basis: "averages",
  });
  const catalogRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/v1/players")
      catalogRequests.push(request.url());
  });
  await page.goto("/");
  await page.getByRole("link", { name: "Skip to main content" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  await expect(page).toHaveURL(/\/$/);
  await expect(
    page.getByRole("link", { name: "Player discovery" }),
  ).toHaveAttribute("aria-current", "page");
  await expect(
    page.getByRole("heading", { name: "Player discovery" }),
  ).toBeVisible();
  const nfl = await nflLoaded;
  if (nfl.total) {
    await expect(
      page.getByRole("columnheader", { name: "PPR", exact: true }),
    ).toBeVisible();
  } else {
    await expect(
      page.getByText("No players match these filters."),
    ).toBeVisible();
  }
  await page.screenshot({
    path: "test-results/discovery-nfl.png",
    fullPage: true,
  });
  const nbaLoaded = discoveryResponse({ sport: "NBA", ranked_only: "true" });
  await page.getByRole("button", { name: "NBA", exact: true }).click();
  const data = await nbaLoaded;
  if (data.total) {
    await expect(
      page.getByRole("columnheader", { name: "PTS", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("columnheader", { name: "FPTS" }),
    ).toHaveAttribute("aria-sort", "descending");
    await page.screenshot({
      path: "test-results/discovery-nba.png",
      fullPage: true,
    });
    const filtered = discoveryResponse({ sport: "NBA", q: data.items[0].name });
    await page.getByLabel("Search names or aliases").fill(data.items[0].name);
    expect((await filtered).items[0].rank).toBe(1);
    await page
      .getByRole("button", { name: data.items[0].name, exact: true })
      .first()
      .click();
    await expect(
      page.getByRole("dialog", { name: "Discovered player details" }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Close player", exact: true })
      .click();
  } else
    await expect(
      page.getByText("No players match these filters."),
    ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/discovery-mobile.png",
    fullPage: true,
  });
  await page.getByLabel("Search names or aliases").fill("");
  await page.getByRole("button", { name: "NFL", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Position" })
    .selectOption("FANTASY");
  await page.getByRole("combobox", { name: "Stats" }).selectOption("stats");
  await page.getByRole("button", { name: "More filters" }).click();
  const retired = discoveryResponse({
    sport: "NFL",
    roster_status: "retired",
    stat_basis: "stats",
    current_only: "false",
    ranked_only: "false",
  });
  await page
    .getByRole("combobox", { name: "Roster status" })
    .selectOption("retired");
  const matches = await retired;
  if (matches.total) {
    await expect(
      page
        .getByRole("table", { name: "Discovered players" })
        .getByText("Reported retired")
        .first(),
    ).toBeVisible();
    await expect(
      page
        .getByRole("button", { name: matches.items[0].name, exact: true })
        .first(),
    ).toBeVisible();
  } else {
    await expect(
      page.getByText("No players match these filters."),
    ).toBeVisible();
  }
  await page
    .getByRole("combobox", { name: "Player pool" })
    .selectOption("current");
  const defenseLoaded = discoveryResponse({
    asset_type: "TEAM_DEFENSE",
    position: "D/ST",
    current_only: "true",
  });
  await page.getByRole("combobox", { name: "Position" }).selectOption("D/ST");
  const defenses = await defenseLoaded;
  if (defenses.total) {
    await expect(
      page.getByRole("columnheader", { name: "Sacks", exact: true }),
    ).toBeVisible();
  } else {
    await expect(
      page.getByText("No players match these filters."),
    ).toBeVisible();
  }
  await expect(
    page.getByRole("columnheader", { name: "PPR", exact: true }),
  ).toHaveCount(0);
  expect(catalogRequests).toEqual([]);
  await page.getByRole("link", { name: "Player catalog" }).click();
  await expect(
    page.getByRole("heading", { name: "Player catalog" }),
  ).toBeVisible();
});

test("preserves public discovery filters when navigating between screens", async ({
  page,
}) => {
  await page.goto("/#discover");
  await page.getByRole("button", { name: "NBA", exact: true }).click();
  await page.getByRole("combobox", { name: "Position" }).selectOption("PG");
  await page.getByLabel("Search names or aliases").fill("Sample");
  await page.getByRole("link", { name: "NBA research" }).click();
  await page.getByRole("link", { name: "Player discovery" }).click();
  await expect(
    page.getByRole("button", { name: "NBA", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("combobox", { name: "Position" })).toHaveValue(
    "PG",
  );
  await expect(page.getByLabel("Search names or aliases")).toHaveValue(
    "Sample",
  );
});
