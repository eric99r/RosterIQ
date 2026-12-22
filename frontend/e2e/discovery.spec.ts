import { expect, test } from "@playwright/test";

test("discovery filters live identities and fits a mobile viewport", async ({
  page,
  request,
}) => {
  const response = await request.get(
    "/api/v1/discovery/players?sport=NBA&current_only=true&ranked_only=true&sort=performance&direction=desc&limit=1",
  );
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  const nflResponse = await request.get(
    "/api/v1/discovery/players?sport=NFL&position=FANTASY&current_only=true&ranked_only=true&sort=performance&direction=desc&limit=1",
  );
  expect(nflResponse.ok()).toBeTruthy();
  const nfl = await nflResponse.json();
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
  const nbaLoaded = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/discovery/players?") &&
      new URL(response.url()).searchParams.get("sport") === "NBA",
  );
  await page.getByRole("button", { name: "NBA", exact: true }).click();
  expect((await nbaLoaded).ok()).toBeTruthy();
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
    await page.getByLabel("Search names or aliases").fill(data.items[0].name);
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
  const retired = await request.get(
    "/api/v1/discovery/players?sport=NFL&position=FANTASY&roster_status=retired&sort=performance&direction=desc&stat_basis=stats",
  );
  expect(retired.ok()).toBeTruthy();
  const matches = await retired.json();
  await page
    .getByRole("combobox", { name: "Roster status" })
    .selectOption("retired");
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
  const defenseLoaded = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/discovery/players?") &&
      new URL(response.url()).searchParams.get("asset_type") === "TEAM_DEFENSE",
  );
  await page.getByRole("combobox", { name: "Position" }).selectOption("D/ST");
  expect((await defenseLoaded).ok()).toBeTruthy();
  const defenseResponse = await request.get(
    "/api/v1/discovery/players?sport=NFL&asset_type=TEAM_DEFENSE&position=D/ST&current_only=true&limit=1",
  );
  expect(defenseResponse.ok()).toBeTruthy();
  const defenses = await defenseResponse.json();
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
