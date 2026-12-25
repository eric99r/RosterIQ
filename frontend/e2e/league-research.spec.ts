import { expect, test } from "@playwright/test";

test("league context stays usable on mobile and keeps ownership when provider access fails", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/profiles/managed-teams?*", (route) =>
    route.fulfill({
      json: {
        total: 1,
        items: [
          {
            id: "demo-team",
            team: { name: "Example test roster with a long team name" },
            league: {
              name: "Example fantasy league with a long name",
              platform: "espn",
              sport: "NFL",
              season: 2026,
            },
          },
        ],
      },
    }),
  );
  await page.route("**/managed-teams/demo-team/research-context*", (route) =>
    route.fulfill({
      json: {
        snapshot_id: "demo-snapshot",
        freshness: "fresh",
        coverage: "complete_league",
        settings_version: 2,
        scoring_format: "points",
        missing_settings: [],
        provider_status: route.request().url().includes("availability_offset")
          ? "unavailable"
          : "unchecked",
        entries: [],
      },
    }),
  );
  await page.goto("/#discover");
  await page.getByRole("button", { name: "Use my league" }).click();
  const context = page.getByRole("region", { name: "League research context" });
  const team = context.getByRole("combobox", { name: "Active league team" });
  await team.selectOption("demo-team");
  await expect(context.getByText(/Complete league snapshot/)).toBeVisible();
  await context
    .getByRole("combobox", { name: /League availability/ })
    .selectOption("owned");
  await expect(context.getByRole("status")).toHaveText(
    /results on this page match the league filter/,
  );
  await context
    .getByRole("button", { name: "Check provider availability" })
    .click();
  await expect(context.getByRole("alert")).toHaveText(/Saved roster evidence/);
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    )
    .toBe(true);
});
