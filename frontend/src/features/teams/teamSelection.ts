import { getJson } from "../../shared/api";

export const root = "/api/v1/profiles";
const key = "rosteriq.activeManagedTeam";
export type Platform = "yahoo" | "espn" | "sleeper";
export const platformName: Record<Platform, string> = {
  yahoo: "Yahoo",
  espn: "ESPN",
  sleeper: "Sleeper",
};
export type SettingsSource = Platform | "manual";
type RuleDetails = Record<string, unknown>;

export const slotLabel: Record<string, string> = {
  starter: "Starter",
  bench: "Bench",
  injured: "IR",
  taxi: "Taxi",
  other: "Other",
};

export interface Settings {
  version: number;
  configuration_complete: boolean;
  missing_settings: string[];
  settings: {
    league_size: number | null;
    scoring_format: string | null;
    scoring_weights?: Record<string, number | null> | null;
    scoring_modifiers?: { rule: string; parameters: RuleDetails }[] | null;
    categories?: { key: string; direction: string | null }[] | null;
    lineup_locks?: {
      mode: string | null;
      details: RuleDetails | null;
    } | null;
    waivers?: {
      mode: string | null;
      details: RuleDetails | null;
    } | null;
    transactions?: {
      weekly_add_limit: { maximum: number | null } | null;
      season_add_limit: { maximum: number | null } | null;
      details: RuleDetails | null;
    } | null;
    roster_slots:
      | {
          slot: string;
          kind: string;
          count: number;
          eligible_positions: string[] | null;
        }[]
      | null;
  };
}
export interface Managed {
  id: string;
  account: { platform: Platform; display_name: string | null };
  team: { name: string | null; external_team_id: string };
  league: {
    name: string | null;
    platform: Platform;
    sport: "NFL" | "NBA";
    season: number;
    current_settings: Settings;
  };
}
export function savedTeam() {
  try {
    return localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}
export function persistTeam(id: string) {
  try {
    if (id) localStorage.setItem(key, id);
    else localStorage.removeItem(key);
  } catch {
    // Selection remains usable when browser storage is unavailable.
  }
}
export async function getTeams(signal: AbortSignal) {
  const items: Managed[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await getJson<{ items: Managed[]; total: number }>(
      `${root}/managed-teams?limit=100&offset=${offset}`,
      signal,
    );
    items.push(...page.items);
    if (items.length >= page.total || page.items.length < 100) return items;
  }
}
export const teamName = (team: Managed) =>
  team.team.name || team.team.external_team_id;
export const seasonLabel = (team: Managed) =>
  team.league.sport === "NBA"
    ? `${team.league.season}–${String(team.league.season + 1).slice(-2)}`
    : String(team.league.season);
