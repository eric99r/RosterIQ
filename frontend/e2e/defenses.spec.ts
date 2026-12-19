import { expect, test } from "@playwright/test";

test("NFL defense research and discovery", async ({ page, request }) => {
  const response = await request.get("/api/v1/nfl/defenses");
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#nfl");
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("D/ST");
  if (!data.source_status.last_successful_run) {
    await expect(page.getByText(/Use Refresh D\/ST/)).toBeVisible();
    return;
  }
  const name = data.items[0].name;
  await page.getByRole("button", { name, exact: true }).click();
  await expect(
    page.getByRole("table", { name: "Game logs for " + name }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.goto("/#discover");
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("D/ST");
  await expect(page.getByText("32 matching identities")).toBeVisible();
});
