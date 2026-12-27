import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import MatchupPlanner from "./MatchupPlanner";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it("plans a manual swap without provider access and keeps matchup inputs after reload", async () => {
  const user = userEvent.setup();
  const planner = <MatchupPlanner managedId="demo" dropId="" pickups={[]} />;
  const { unmount } = render(planner);
  const input = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  input("Matchup start", "2026-12-21");
  input("Matchup end", "2026-12-27");
  await user.click(screen.getByText("Enter current scoreboard"));
  input("Current your team PTS", "10");
  input("Current opponent PTS", "10");
  await user.click(screen.getByText("Enter remaining production estimates"));
  input("Remaining your team PTS", "20");
  input("Remaining opponent PTS", "25");
  await user.selectOptions(screen.getByLabelText("Pickup to model"), "manual");
  await user.click(screen.getByText("Enter player estimates per game"));
  input("Per game pickup PTS", "14");
  input("Per game drop PTS", "10");
  input("Usable starts for pickup", "2");
  input("Usable starts lost with drop", "2");
  const table = screen.getByRole("table", {
    name: "Category margins and estimated outcomes",
  });
  const row = within(table).getByRole("row", { name: /^PTS/ });
  expect(within(row).queryByText(/Could swing/)).toBeNull();
  await user.click(
    screen.getByRole("checkbox", { name: /I checked eligible slots/ }),
  );
  expect(within(row).getByText(/Could swing/)).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Add upcoming matchup" }),
  );
  expect(
    screen.getByRole("table", { name: "Same pickup across saved matchups" }),
  ).toBeVisible();
  unmount();
  render(planner);
  expect(screen.getByLabelText("Matchup start")).toHaveValue("2026-12-21");
  expect(
    within(
      screen.getByRole("table", {
        name: "Category margins and estimated outcomes",
      }),
    ).getByText("10 vs 10"),
  ).toBeVisible();
});
