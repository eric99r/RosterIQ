import { expect, test } from "@playwright/test";

test("discovery filters live identities and fits a mobile viewport", async ({
  page,
  request,
}) => {
  const response = await request.get(
    "/api/v1/discovery/players?sport=NBA&current_only=true&limit=1",
  );
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#discover");
  await expect(
    page.getByRole("heading", { name: "Player discovery" }),
  ).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "PPR", exact: true })).toBeVisible();
  await page.screenshot({ path: "test-results/discovery-nfl.png", fullPage: true });
  await page
    .getByRole("button", { name: "NBA", exact: true })
    .click();
  if (data.total) {
    await expect(page.getByRole("columnheader", { name: "PTS", exact: true })).toBeVisible();
    await page.screenshot({ path: "test-results/discovery-nba.png", fullPage: true });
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
  await page
    .getByRole("button", { name: "NFL", exact: true })
    .click();
  await page.getByRole("combobox", { name: "Position" }).selectOption("FANTASY");
  await page.getByRole("combobox", { name: "Sort players" }).selectOption("name");
  const retired = await request.get(
    "/api/v1/discovery/players?sport=NFL&roster_status=retired",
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
  await page.getByRole("combobox", { name: "Player pool" }).selectOption("current");
  await page.getByRole("combobox", { name: "Position" }).selectOption("D/ST");
  await expect(page.getByRole("columnheader", { name: "Sacks", exact: true })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "PPR", exact: true })).toHaveCount(0);
});
