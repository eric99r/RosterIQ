import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import WaiverBoard from "./WaiverBoard";

const props = {
  managedId: "hoops",
  snapshotId: "first",
  categoryKeys: ["REB", "AST"],
  onPlan: vi.fn(),
};

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("requires league coverage and rereads the team's strategy on refresh", async () => {
  const fetcher = vi.fn(async (path: string, options: RequestInit) => {
    expect(options.method).toBe("GET");
    const params = new URL(path, "http://localhost").searchParams;
    const saved = params.getAll("priority");
    return Response.json({
      status: "checked",
      observed_at: null,
      next_offset: null,
      from_date: "2026-11-01",
      through_date: "2026-11-30",
      candidates: 2,
      needs: ["REB"],
      priorities: saved.length ? saved : ["REB"],
      priority_source: saved.length ? "saved" : "below_median",
      items: [],
    });
  });
  vi.stubGlobal("fetch", fetcher);
  const user = userEvent.setup();
  const { rerender } = render(<WaiverBoard {...props} ready={false} />);
  expect(screen.getByText(/Sync a fresh/)).toBeVisible();
  expect(screen.queryByRole("button")).toBeNull();
  rerender(<WaiverBoard {...props} ready />);
  expect(fetcher).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Rank pickups" }));
  expect(await screen.findByText("Team needs")).toBeVisible();
  expect(screen.getByText(/No positive swaps/)).toBeVisible();
  localStorage.setItem(
    "rosteriq.categoryPriorities.hoops",
    '["AST","retired"]',
  );
  await user.click(screen.getByRole("button", { name: "Refresh pickups" }));
  expect(await screen.findByText("Saved priorities")).toBeVisible();
  expect(screen.getByText("AST")).toBeVisible();
  expect(screen.getByText("REB")).toBeVisible();
  expect(fetcher.mock.calls[1][0]).toBe(
    "/api/v1/profiles/managed-teams/hoops/waiver-board?snapshot_id=first&availability_offset=0&priority=AST",
  );
});
