export type Sport = "NFL" | "NBA";
export interface AdvancedMetric {
  label: string;
  unit: string;
  definition: string;
  value: number | null;
  numerator: number | null;
  denominator: number | null;
  sample_count: number;
  expected_count: number;
  minimum_count: number;
  reason: string | null;
}
export function advancedValue(metric?: AdvancedMetric) {
  return metric?.value == null
    ? "—"
    : `${metric.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}${metric.unit === "%" ? "%" : ""}`;
}
export function advancedEvidence(metric?: AdvancedMetric) {
  return metric
    ? `${metric.definition}; ${metric.sample_count}/${metric.expected_count} games; minimum ${metric.minimum_count}; ${metric.reason?.replaceAll("_", " ") ?? "complete"}`
    : "Unavailable";
}
export interface OpportunityShare {
  value: number | null;
  numerator: number | null;
  denominator: number | null;
  expected_logs: number;
  valid_logs: number;
  missing_player_logs: number;
  missing_team_logs: number;
  invalid_logs: number;
  zero_team_logs: number;
  complete: boolean;
}
export interface Player {
  id: string;
  provider: string;
  provider_player_id: string;
  name: string;
  sport: Sport;
  team: string | null;
  position: string | null;
  created_at: string;
  roster_team?: string | null;
  roster_status?: string;
  roster_freshness?: string;
  provider_status?: string | null;
  provider_active?: boolean | null;
  roster_fetched_at?: string | null;
  nflverse_roster?: {
    status: string;
    team: string;
    week: number;
    season: number;
    fetched_at: string;
  } | null;
}
export interface PlayerPage {
  items: Player[];
  total: number;
  limit: number;
  offset: number;
}

export async function getJson<T>(
  path: string,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(path, {
    signal,
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}

export function listPlayers(
  sport: Sport | "",
  q: string,
  offset: number,
  signal?: AbortSignal,
  rosterStatus = "",
) {
  const params = new URLSearchParams({
    limit: "20",
    offset: String(offset),
    fantasy_only: "true",
  });
  if (rosterStatus) params.set("roster_status", rosterStatus);
  if (sport) params.set("sport", sport);
  if (q.trim()) params.set("q", q.trim());
  return getJson<PlayerPage>(`/api/v1/players?${params}`, signal);
}

export const rosterLabels: Record<string, string> = {
  unknown: "Unknown roster status",
  team_not_provided: "Team not provided",
  team_reported: "Team reported",
  retired: "Reported retired",
  free_agent: "Reported free agent",
  conflicting: "Conflicting evidence",
  missing_from_source: "Missing from source",
  stale: "Stale evidence",
};
export function rosterLabel(status?: string, freshness?: string) {
  return (
    (rosterLabels[status || "unknown"] || status) +
    (freshness === "stale" ? " · Stale" : "")
  );
}
