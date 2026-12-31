import { expect, test } from "@playwright/test";

test("My Teams handles existing or empty managed teams", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/v1/profiles/managed-teams");
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  await page.goto("/#teams");
  await expect(page.getByRole("heading", { name: "My Teams" })).toBeVisible();
  if (!data.total)
    await expect(page.getByText("No managed teams yet")).toBeVisible();
  else
    await expect(
      page.getByRole("combobox", { name: "Active fantasy team" }),
    ).toBeVisible();
});

test("Yahoo connection reflects local OAuth configuration", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/v1/profiles/yahoo/status");
  expect(response.ok()).toBeTruthy();
  const status = await response.json();
  await page.goto("/#teams");
  await page
    .getByRole("button", { name: "Connect Yahoo", exact: true })
    .click();
  const panel = page.getByRole("region", { name: "Connect Yahoo" });
  await expect(
    panel.getByRole("heading", { name: "Connect Yahoo NBA" }),
  ).toBeVisible();
  const authorize = panel.getByRole("button", {
    name: /Authorize Yahoo account|Reconnect Yahoo/,
  });
  if (status.configured) await expect(authorize).toBeEnabled();
  else {
    await expect(authorize).toBeDisabled();
    await expect(
      panel.getByRole("link", { name: "Apply for API access" }),
    ).toBeVisible();
  }
});

test("ESPN connection supports public and configured account modes", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/v1/profiles/espn/status");
  expect(response.ok()).toBeTruthy();
  const status = await response.json();
  await page.goto("/#teams");
  await page.getByRole("button", { name: "Connect ESPN", exact: true }).click();
  const panel = page.getByRole("region", { name: "Connect ESPN" });
  await expect(
    panel.getByRole("heading", { name: "Connect ESPN NFL" }),
  ).toBeVisible();
  await panel.getByLabel("ESPN league ID").fill("123456");
  await expect(
    panel.getByRole("button", { name: "Find ESPN league" }),
  ).toBeEnabled();
  await panel.getByLabel("ESPN access").selectOption("private");
  const discover = panel.getByRole("button", { name: "Find my ESPN teams" });
  if (status.private_configured) await expect(discover).toBeEnabled();
  else await expect(discover).toBeDisabled();
});

test("imports three example rosters and restores the selected team", async ({
  page,
}) => {
  test.skip(
    process.env.PROFILE_FIXTURES !== "1",
    "Writes sample profiles only in the isolated browser database",
  );
  await page.goto("/#teams");
  await expect(page.getByText("No managed teams yet")).toBeVisible();
  for (const [example, name] of [
    ["yahoo", "Demo Hoops"],
    ["espn", "Demo Gridiron"],
    ["sleeper", "Demo Waiver Watch"],
  ]) {
    await page
      .getByRole("button", { name: "Import roster", exact: true })
      .click();
    await page.getByLabel("Demo roster").selectOption(example);
    await page.getByRole("button", { name: "Preview demo" }).click();
    await expect(
      page.getByRole("table", { name: "Roster import preview" }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Apply roster", exact: true })
      .click();
    await expect(
      page.getByRole("table", { name: `Roster for ${name}` }),
    ).toBeVisible();
    await expect(
      page.getByText("Stale snapshot", { exact: true }),
    ).toBeVisible();
  }
  await expect(page.getByRole("button", { name: /Demo Hoops/ })).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Demo Gridiron/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Demo Waiver Watch/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Demo Hoops/ }).click();
  await expect(
    page.getByRole("table", { name: "Roster for Demo Hoops" }),
  ).toBeVisible();
  const selected = await page
    .getByRole("combobox", { name: "Active fantasy team" })
    .inputValue();
  await page.reload();
  await expect(
    page.getByRole("combobox", { name: "Active fantasy team" }),
  ).toHaveValue(selected);
  await expect(
    page.getByRole("table", { name: "Roster for Demo Hoops" }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Go to matchup planner" }).click();
  const planner = page.getByRole("region", { name: "NBA matchup planner" });
  await expect(planner).toBeFocused();
  await planner.getByText("Enter current scoreboard", { exact: true }).click();
  await planner.getByText("Enter remaining production estimates").click();
  await planner.getByLabel("Pickup to model").selectOption("manual");
  await planner.getByText("Enter player estimates per game").click();
  await planner.getByLabel("Current your team FG% attempts").fill("280");
  await planner.getByLabel("Current opponent FG% makes").fill("120");
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    const fields = planner.locator('input[aria-label*="FG%"]');
    await expect(fields).toHaveCount(12);
    const contained = await fields.evaluateAll((inputs) =>
      inputs.every((input) => {
        const cell = input.closest("td")!.getBoundingClientRect();
        const field = input.getBoundingClientRect();
        return (
          field.width > 50 &&
          field.left >= cell.left &&
          field.right <= Math.min(cell.right, window.innerWidth)
        );
      }),
    );
    expect(contained).toBe(true);
  }
  await expect(
    planner.getByLabel("Current your team FG% attempts"),
  ).toHaveValue("280");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});
