import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import SettingsReview from "./SettingsReview";
import type { Settings } from "./teamSelection";

const version: Settings = {
  version: 1,
  configuration_complete: false,
  missing_settings: ["categories.direction"],
  settings: {
    league_size: 10,
    scoring_format: "categories",
    categories: [
      { key: "PTS", direction: "higher" },
      { key: "TO", direction: "lower" },
    ],
    roster_slots: null,
  },
};

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it("keeps personal category choices separate from manually imported league rules", async () => {
  const user = userEvent.setup();
  const { rerender, unmount } = render(
    <SettingsReview managedId="first" source="manual" version={version} />,
  );
  await user.click(screen.getByText(/League settings · version 1/));
  expect(screen.getByText("Manually imported")).toBeVisible();
  const points = screen.getByRole("checkbox", { name: "PTS" });
  await user.click(points);
  expect(points).toBeChecked();
  expect(screen.getByText("PTS · higher")).toBeVisible();
  expect(screen.getByText("TO · lower")).toBeVisible();

  rerender(
    <SettingsReview managedId="second" source="yahoo" version={version} />,
  );
  expect(screen.getByText("Imported from Yahoo")).toBeVisible();
  expect(screen.getByRole("checkbox", { name: "PTS" })).not.toBeChecked();
  unmount();
  render(
    <SettingsReview managedId="first" source="manual" version={version} />,
  );
  await user.click(screen.getByText(/League settings · version 1/));
  expect(screen.getByRole("checkbox", { name: "PTS" })).toBeChecked();
});
