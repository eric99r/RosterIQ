import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import Trends from "./Trends";

let failTrends = false;
let failLogs = false;
let failStatus = false;
const fetcher = vi.fn();
const trend = {
  provider_player_id: "sample",
  name: "Sample Guard",
  team: "BOS",
  position: "G",
  role: {
    label: "rising",
    fields: ["minutes"],
    recent: { average: 30 },
    baseline: { average: 20 },
    absolute_delta: 10,
    relative_delta_pct: 50,
    reasons: [],
    threshold: { effective_absolute: 2 },
  },
  production: {
    label: "steady",
    fields: ["points"],
    recent: { average: 0 },
    baseline: { average: 0 },
    absolute_delta: 0,
    relative_delta_pct: null,
    reasons: [],
    threshold: { effective_absolute: 2 },
  },
  recent_window: {
    games: 1,
    requested_games: 1,
    minimum_games: 1,
    start: "2026-11-06",
    end: "2026-11-06",
    game_ids: ["recent"],
  },
  baseline_window: {
    games: 1,
    requested_games: 1,
    minimum_games: 1,
    start: "2026-11-01",
    end: "2026-11-01",
    game_ids: ["baseline"],
  },
  rule_version: "observed-opportunity-v1",
  denominator: "explicitly played records",
};
const json = (data: unknown) => new Response(JSON.stringify(data));
beforeEach(() => {
  failTrends = false;
  failLogs = false;
  failStatus = false;
  fetcher.mockReset();
  fetcher.mockImplementation(async (input: string) => {
    const url = new URL(input, "http://localhost");
    if (url.pathname.endsWith("/status"))
      return failStatus
        ? new Response("{}", { status: 503 })
        : json({ supported_seasons: [2026, 2025, 2024, 2023] });
    if (url.pathname.endsWith("/games"))
      return failLogs
        ? new Response("{}", { status: 503 })
        : json({
            items: [
              {
                game_id: "recent",
                gameday: "2026-11-06",
                team: "BOS",
                opponent: "NY",
                stats: { minutes: 30, points: 0 },
              },
              {
                game_id: "baseline",
                gameday: "2026-11-01",
                team: "BOS",
                opponent: "PHI",
                stats: { minutes: null, points: 0 },
              },
              {
                game_id: "outside",
                gameday: "2026-10-20",
                team: "BOS",
                opponent: "MIA",
                stats: { minutes: 50, points: 50 },
              },
            ],
          });
    if (failTrends) return new Response("{}", { status: 503 });
    const short =
      url.searchParams.get("role_label") === "insufficient_evidence";
    const empty = url.searchParams.get("q") === "Nobody";
    const item = short
      ? {
          ...trend,
          role: {
            ...trend.role,
            label: "insufficient_evidence",
            recent: { average: null },
            absolute_delta: null,
            reasons: ["short_recent_sample", "missing_recent_metric"],
          },
        }
      : trend;
    return json({
      items: empty ? [] : [item],
      total: empty ? 0 : 25,
      season: 2026,
      as_of: "2026-12-02",
      source_status: {
        source: "sportsdataverse",
        freshness: "stale",
        age_seconds: 172800,
        last_successful_run: { ended_at: "2026-11-30T12:00:00Z" },
        latest_run: { effective_status: "failed" },
      },
    });
  });
  vi.stubGlobal("fetch", fetcher);
});

it("filters direction, position, windows and sport; resets pagination", async () => {
  const user = userEvent.setup();
  render(<Trends />);
  await screen.findByRole("button", { name: "Inspect Sample Guard" });
  expect(screen.getByLabelText("Compare windows")).toHaveValue("5,10");
  await user.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() =>
    expect(fetcher.mock.calls.some(([url]) => url.includes("offset=12"))).toBe(
      true,
    ),
  );
  await user.selectOptions(screen.getByLabelText("Position"), "G");
  await user.selectOptions(screen.getByLabelText("Compare windows"), "3,3");
  await user.click(screen.getByRole("button", { name: "Falling" }));
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        ([url]) =>
          url.includes("position=G") &&
          url.includes("role_label=falling") &&
          url.includes("offset=0") &&
          url.includes("baseline_games=3"),
      ),
    ).toBe(true),
  );
  await user.selectOptions(
    screen.getByLabelText("Trend dimension"),
    "production",
  );
  await waitFor(() =>
    expect(
      fetcher.mock.calls.some(
        ([url]) =>
          url.includes("production_label=falling") &&
          !url.includes("role_label"),
      ),
    ).toBe(true),
  );
  await user.click(screen.getByRole("button", { name: "NFL" }));
  await screen.findByRole("button", { name: "Inspect Sample Guard" });
  expect(screen.getByLabelText("Position")).toHaveValue("");
  expect(screen.getByLabelText("Compare windows")).toHaveValue("3,3");
  expect(screen.getByRole("button", { name: "All trends" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

it("shows source age, zero versus missing, and exact disjoint supporting games", async () => {
  const user = userEvent.setup();
  render(<Trends />);
  const inspect = await screen.findByRole("button", {
    name: "Inspect Sample Guard",
  });
  expect(screen.getByLabelText("Trend data freshness")).toHaveTextContent(
    "48 hours",
  );
  expect(screen.getByLabelText("Trend data freshness")).toHaveTextContent(
    "Latest import attempt: failed",
  );
  await user.click(inspect);
  const dialog = screen.getByRole("dialog", { name: "Trend evidence" });
  await within(dialog).findByText("BOS vs NY");
  expect(within(dialog).queryByText("BOS vs MIA")).not.toBeInTheDocument();
  const recent = within(dialog).getByRole("region", { name: "Recent games" });
  const baseline = within(dialog).getByRole("region", {
    name: "Baseline games",
  });
  expect(within(recent).getByRole("cell", { name: "0" })).toBeVisible();
  expect(within(baseline).getByRole("cell", { name: "—" })).toBeVisible();
  await user.click(
    within(dialog).getByRole("button", { name: "Close trend evidence" }),
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(inspect).toHaveFocus();
});

it("handles insufficient history and empty search without inventing values", async () => {
  const user = userEvent.setup();
  render(<Trends />);
  await screen.findByRole("button", { name: "Inspect Sample Guard" });
  await user.click(
    screen.getByRole("button", { name: "Insufficient evidence" }),
  );
  await screen.findByText(/Too few recent games · Recent values are missing/);
  expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  await user.type(screen.getByLabelText("Search trends"), "Nobody");
  await screen.findByRole("heading", { name: "No matching trend evidence." });
  expect(
    screen.queryByRole("button", { name: "Next" }),
  ).not.toBeInTheDocument();
});

it("recovers from trend, season and log failures independently", async () => {
  failTrends = true;
  failStatus = true;
  const user = userEvent.setup();
  render(<Trends />);
  await screen.findByRole("button", { name: "Retry trends" });
  expect(
    screen.getByRole("button", { name: "Retry season choices" }),
  ).toBeVisible();
  failTrends = false;
  failStatus = false;
  await user.click(screen.getByRole("button", { name: "Retry trends" }));
  const inspect = await screen.findByRole("button", {
    name: "Inspect Sample Guard",
  });
  failLogs = true;
  await user.click(inspect);
  await screen.findByRole("button", { name: "Retry game logs" });
  failLogs = false;
  await user.click(screen.getByRole("button", { name: "Retry game logs" }));
  await screen.findByText("BOS vs NY");
});
