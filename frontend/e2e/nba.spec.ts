import { expect, test } from "@playwright/test";

test("NBA research supports imported logs and mobile layout", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/v1/nba/players?limit=1");
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#nba");
  await expect(
    page.getByRole("heading", { name: "Numbers behind the game" }),
  ).toBeVisible();
  if (data.total) {
    await page
      .getByRole("button", { name: data.items[0].name, exact: true })
      .click();
    await expect(
      page
        .getByRole("region", { name: "NBA game logs" })
        .getByRole("table", { name: /Game logs for/ }),
    ).toBeVisible();
  } else
    await expect(
      page.getByText(/No matching imported NBA games/),
    ).toBeVisible();
  await page.screenshot({
    path: "test-results/nba-research-desktop.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByLabel("Search players")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/nba-research-mobile.png",
    fullPage: true,
  });
  await page.route("**/api/v1/nba/refresh*", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: "{}" }),
  );
  await page
    .getByRole("button", { name: "Force refresh", exact: true })
    .click();
  await expect(
    page.getByText("Refresh failed. Previous data is retained."),
  ).toBeVisible();
});
