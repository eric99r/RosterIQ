import { useEffect, useState } from "react";
import { getJson, type Sport } from "../../../shared/api";
import {
  getTeams,
  persistTeam,
  root,
  savedTeam,
  type Managed,
} from "../../teams/teamSelection";

export type Status = "owned" | "available" | "waivers" | "unknown" | "stale";
type AssetType = "ATHLETE" | "TEAM_DEFENSE";
type Evidence = {
  asset_id: string;
  asset_type: AssetType;
  statistical_key: string | null;
  status: Exclude<Status, "unknown" | "stale">;
  on_my_team: boolean;
  eligible_positions: string[] | null;
};
interface Context {
  snapshot_id: string | null;
  observed_at: string | null;
  freshness: "fresh" | "stale" | "unknown";
  coverage: "complete_league" | "team_only" | "unknown";
  settings_version: number | null;
  scoring_format: string | null;
  missing_settings: string[];
  provider_status:
    | "unchecked"
    | "checked"
    | "unavailable"
    | "unsupported"
    | "needs_snapshot";
  provider_observed_at: string | null;
  next_offset: number | null;
  entries: Evidence[];
}
export function useLeagueResearch(sport: Sport, season?: number) {
  const [activeId, setActiveId] = useState(savedTeam);
  const [enabled, setEnabled] = useState(() => Boolean(savedTeam()));
  const [teams, setTeams] = useState<Managed[]>();
  const [listError, setListError] = useState(false);
  const [listRetry, setListRetry] = useState(0);
  const [retry, setRetry] = useState(0);
  const [filter, setFilter] = useState<Status | "">("");
  const [scan, setScan] = useState<{ offset: number; snapshot: string }>();
  const [result, setResult] = useState<{
    key: string;
    value: Context | null;
  }>();

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    getTeams(controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) {
          setTeams(items);
          setListError(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setListError(true);
      });
    return () => controller.abort();
  }, [enabled, listRetry]);

  const choices = (teams ?? []).filter((item) => item.league.sport === sport);
  const team = choices.find((item) => item.id === activeId);
  const seasonMismatch =
    !!team && season !== undefined && team.league.season !== season;
  const eligibleTeamId = seasonMismatch ? undefined : team?.id;
  const params = scan
    ? `?availability_offset=${scan.offset}&snapshot_id=${encodeURIComponent(scan.snapshot)}`
    : "";
  const key = eligibleTeamId
    ? `${eligibleTeamId}/research-context${params}`
    : "";
  const context = key && result?.key === key ? result.value : undefined;

  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    getJson<Context>(`${root}/managed-teams/${key}`, controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) setResult({ key, value });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ key, value: null });
      });
    return () => controller.abort();
  }, [key, retry]);

  const byAsset = new Map(
    context?.entries.map((item) => [item.asset_id, item]),
  );
  const byStat = new Map<string, Evidence | null>();
  for (const item of context?.entries ?? []) {
    if (item.statistical_key === null) continue;
    const id = `${item.asset_type}:${item.statistical_key}`;
    byStat.set(id, byStat.has(id) ? null : item);
  }
  const badge = (evidence?: Evidence | null) => {
    if (!context) return null;
    const status: Status = !evidence
      ? "unknown"
      : context.freshness === "stale"
        ? "stale"
        : context.freshness === "unknown"
          ? "unknown"
          : evidence.status;
    return { status, evidence };
  };
  const asset = (id: string | null) => badge(id ? byAsset.get(id) : undefined);
  const statistical = (id: string, type: AssetType = "ATHLETE") =>
    badge(byStat.get(`${type}:${id}`));
  const matches = (item: ReturnType<typeof badge>) =>
    !context || !filter || item?.status === filter;

  function select(id: string) {
    setActiveId(id);
    setFilter("");
    setScan(undefined);
    setResult(undefined);
    persistTeam(id);
  }
  function reload() {
    setResult(undefined);
    setScan(undefined);
    setRetry((value) => value + 1);
  }
  function check(offset: number) {
    if (context?.snapshot_id) {
      setResult(undefined);
      setScan({ offset, snapshot: context.snapshot_id });
      setRetry((value) => value + 1);
    }
  }
  return {
    asset,
    check,
    choices,
    context,
    enabled,
    enable: () => setEnabled(true),
    filter,
    listError,
    matches,
    reload,
    retryTeams: () => setListRetry((value) => value + 1),
    scan,
    seasonMismatch,
    select,
    setFilter,
    statistical,
    team,
    teams,
  };
}
