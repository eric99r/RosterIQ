import { expect, test } from "@playwright/test";

test("standalone trends navigation, live evidence and mobile layout", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/v1/trends?sport=NBA&limit=1");
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#trends");
  await expect(
    page.getByRole("heading", { name: "Player trends" }),
  ).toBeVisible();
  await expect(page.getByLabel("Trend data freshness")).toBeVisible();
  if (data.total) {
    const button = page.getByRole("button", {
      name: `Inspect ${data.items[0].name}`,
      exact: true,
    });
    await button.click();
    const dialog = page.getByRole("dialog", { name: "Trend evidence" });
    await expect(
      dialog.getByRole("region", { name: "Recent games" }).getByRole("table"),
    ).toBeVisible();
    await page.screenshot({
      path: "test-results/trend-evidence-desktop.png",
      fullPage: false,
    });
    await page.keyboard.press("Escape");
    await expect(dialog).not.toBeVisible();
    await expect(button).toBeFocused();
  } else
    await expect(
      page.getByRole("heading", { name: "No matching trend evidence." }),
    ).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: "test-results/trends-desktop.png",
    fullPage: false,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByLabel("Compare windows")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/trends-mobile.png",
    fullPage: false,
  });
  if (data.total) {
    await page
      .getByRole("button", {
        name: `Inspect ${data.items[0].name}`,
        exact: true,
      })
      .click();
    const dialog = page.getByRole("dialog", { name: "Trend evidence" });
    await expect(
      dialog.getByRole("region", { name: "Recent games" }).getByRole("table"),
    ).toBeVisible();
    expect(
      await dialog.evaluate(
        (element) => element.scrollWidth <= element.clientWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: "test-results/trend-evidence-mobile.png",
      fullPage: false,
    });
    await dialog.getByRole("button", { name: "Close trend evidence" }).click();
    await expect(dialog).not.toBeVisible();
  }
  await page
    .getByRole("button", { name: "Insufficient evidence", exact: true })
    .click();
  await expect(page.getByLabel("Trend data freshness")).toBeVisible();
  await page.goto("/#nfl");
  await page.getByRole("link", { name: /Explore rising/ }).click();
  await expect(
    page.getByRole("button", { name: "NFL", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Compare windows")).toHaveValue("3,3");
  const defenses = await request.get(
    "/api/v1/trends?sport=NFL&position=D%2FST&limit=1",
  );
  expect(defenses.ok()).toBeTruthy();
  const defenseData = await defenses.json();
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("D/ST");
  await page.getByRole("button", { name: /More filters/ }).click();
  await expect(page.getByLabel("Compare windows")).toHaveValue("3,3");
  await expect(
    page.getByRole("combobox", { name: "Trend dimension" }),
  ).toHaveValue("role");
  if (defenseData.total) {
    await page
      .getByRole("button", {
        name: `Inspect ${defenseData.items[0].name}`,
        exact: true,
      })
      .click();
    const dialog = page.getByRole("dialog", { name: "Trend evidence" });
    const table = dialog
      .getByRole("region", { name: "Recent games" })
      .getByRole("table");
    await expect(
      table.getByRole("columnheader", { name: "Sacks" }),
    ).toBeVisible();
    await expect(
      table.getByRole("columnheader", { name: "Interceptions" }),
    ).toBeVisible();
    await dialog.getByRole("button", { name: "Close trend evidence" }).click();
  } else {
    await expect(
      page.getByRole("heading", { name: "No matching trend evidence." }),
    ).toBeVisible();
  }
  await page.route("**/api/v1/trends?*", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: "{}" }),
  );
  await page.getByRole("button", { name: "Falling", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Retry trends" }),
  ).toBeVisible();
});
