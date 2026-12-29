import { expect, test } from "@playwright/test";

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
  const link = page.url();
  await page.reload();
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
