import { expect, test } from "@playwright/test";

test("NFL defense research and discovery", async ({ page, request }) => {
  const response = await request.get("/api/v1/nfl/defenses");
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#nfl");
  await page.getByRole("combobox", { name: "Values" }).selectOption("averages");
  await page.getByRole("textbox", { name: "Search NFL statistics" }).fill("");
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("D/ST");
  await expect(
    page.getByRole("heading", { name: "NFL research" }),
  ).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Values" })).toHaveValue(
    "averages",
  );
  if (!data.source_status.last_successful_run) {
    await expect(page.getByText(/Use Force refresh NFL data/)).toBeVisible();
    return;
  }
  await expect(
    page.getByRole("table", { name: "NFL season defense statistics" }),
  ).toBeVisible();
  await page
    .getByRole("table", { name: "NFL season defense statistics" })
    .locator("tbody button")
    .first()
    .click();
  await expect(
    page.getByRole("table", { name: /Game logs for/ }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.getByRole("button", { name: "Close game logs" }).click();
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("QB");
  await page.getByRole("button", { name: /More filters/ }).click();
  await expect(page.getByRole("combobox", { name: "Values" })).toHaveValue(
    "averages",
  );
  await page.goto("/#discover");
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("D/ST");
  await expect(page.getByText("32 NFL defenses")).toBeVisible();
});
