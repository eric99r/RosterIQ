import { expect, test } from "@playwright/test";

test("NBA research supports imported logs and mobile layout", async ({
  page,
}) => {
  const loaded = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/nba/players",
  );
  await page.goto("/#nba");
  const response = await loaded;
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await expect(
    page.getByRole("heading", { name: "NBA research" }),
  ).toBeVisible();
  if (data.total) {
    const board = page.locator("table.leaders");
    await expect(board.locator("tbody tr").first()).toBeVisible();
    await expect(
      board.getByRole("columnheader", { name: "FPTS" }),
    ).toHaveAttribute("aria-sort", "descending");
    // Compare each numeric value with its visible heading, including the sort indicator.
    const offsets = await board.evaluate((table: HTMLTableElement) => {
      const row = table.tBodies[0].rows[0];
      const rightEdge = (node: Node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return range.getBoundingClientRect().right;
      };
      return Array.from(table.tHead!.rows[0].cells)
        .slice(2)
        .map((th, i) =>
          Math.abs(
            rightEdge(th.querySelector("button") ?? th) -
              rightEdge(row.cells[i + 2]),
          ),
        );
    });
    expect(Math.max(...offsets)).toBeLessThan(1);
  }
  await page.getByLabel("Statistics").selectOption("advanced");
  if (data.total) {
    await expect(
      page.getByRole("columnheader", { name: "eFG%" }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: data.items[0].name, exact: true })
      .click();
    await expect(
      page
        .getByRole("region", { name: "NBA game logs" })
        .getByRole("table", { name: /Game logs for/ }),
    ).toBeVisible();
    await page
      .getByText("Advanced metrics & definitions", { exact: true })
      .click();
    await expect(
      page.getByRole("columnheader", { name: "Definition", exact: true }),
    ).toBeVisible();
    await page
      .getByText("Home/away and opponent splits", { exact: true })
      .click();
    await expect(
      page.getByRole("table", { name: "Historical performance splits" }),
    ).toBeVisible();
    await expect(page.getByText(/Next 7 days:/)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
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
  if (data.total) {
    const sortButtons = page.locator("table.leaders thead button");
    await expect(sortButtons.first()).toBeVisible();
    expect(
      await sortButtons.evaluateAll((buttons) =>
        buttons.every((button) => button.getBoundingClientRect().height >= 44),
      ),
    ).toBe(true);
  }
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
