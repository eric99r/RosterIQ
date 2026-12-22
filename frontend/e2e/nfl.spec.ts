import { expect, test } from "@playwright/test";

test("NFL research shows API data, game logs, refresh failures, and mobile layout", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/v1/nfl/players?limit=1");
  expect(response.ok()).toBeTruthy();
  const stats = await response.json();
  await page.goto("/#nfl");
  await expect(
    page.getByRole("heading", { name: "NFL research" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Force refresh NFL data/ }),
  ).toBeEnabled();
  await page.getByLabel("Statistics", { exact: true }).selectOption("advanced");
  if (stats.total > 0) {
    await expect(
      page.getByRole("columnheader", { name: /Target Share %/ }),
    ).toBeVisible();
    await expect(
      page.getByRole("columnheader", { name: /PPR SD/ }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: stats.items[0].name, exact: true })
      .click();
    const dialog = page.getByRole("dialog", { name: "NFL game logs" });
    await expect(
      dialog.getByRole("table", { name: /Game logs for/ }),
    ).toBeVisible();
    await expect(
      dialog.getByRole("columnheader", { name: "Team TGT", exact: true }),
    ).toBeVisible();
    await dialog
      .getByText("Home/away and opponent splits", { exact: true })
      .click();
    await expect(
      dialog.getByRole("table", { name: "Historical performance splits" }),
    ).toBeVisible();
    await page.screenshot({
      path: "test-results/nfl-game-logs.png",
      fullPage: true,
    });
    await page.getByRole("button", { name: "Close game logs" }).click();
  } else {
    await expect(
      page.getByText("No statistics in this view yet."),
    ).toBeVisible();
  }
  await page.screenshot({
    path: "test-results/nfl-research-desktop.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByLabel("Statistics", { exact: true })).toBeHidden();
  await page.getByRole("button", { name: /More filters/ }).click();
  await expect(page.getByLabel("Statistics", { exact: true })).toHaveValue(
    "advanced",
  );
  await expect(
    page.getByRole("textbox", { name: "Search NFL statistics" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/nfl-research-mobile.png",
    fullPage: true,
  });
  await page.route("**/api/v1/nfl/refresh?*", (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/json",
      body: '{"detail":"Refresh failed"}',
    }),
  );
  await page.getByRole("button", { name: /Force refresh NFL data/ }).click();
  await expect(page.getByRole("alert")).toContainText(
    "previously imported data is still available",
  );
  if (stats.total > 0) {
    await expect(
      page.getByRole("button", { name: stats.items[0].name, exact: true }),
    ).toBeVisible();
  }
});
