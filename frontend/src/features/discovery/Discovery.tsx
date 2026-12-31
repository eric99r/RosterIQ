import { LeagueBadge, LeagueControls } from "../research/league/LeagueContext";
import { useLeagueResearch } from "../research/league/useLeagueResearch";
import { PositionOptions, TeamInput } from "../../shared/PlayerFilters";
import { Icon, PlayerButton } from "../../shared/SportsUI";
import { useEffect, useRef, useState } from "react";
import {
  getJson,
  rosterLabels,
  rosterLabel,
  type Sport,
} from "../../shared/api";
import GameLogExplorer from "../../shared/GameLogExplorer";
import { comparisonLink } from "./comparisonLink";

interface Source {
  provider: string;
  provider_player_id: string;
  provenance: string;
  identity_id: string;
  review_reason: string | null;
  research: {
    player: string;
    season: number | null;
    asset_type?: string;
  } | null;
}
interface Athlete {
  id: string;
  rank?: number;
  canonical_id: string | null;
  name: string;
  sport: Sport;
  asset_type?: string;
  resolution: string;
  aliases: string[];
  team: string | null;
  position: string | null;
  last_observed: string | null;
  last_observed_team?: string | null;
  season_stats?: {
    season: number;
    logs: number;
    period_end?: string | null;
    stats: Record<string, number | null>;
    averages: Record<string, number | null>;
    rates: Record<string, { value: number | null }>;
  } | null;
  roster_status?: string;
  roster_freshness?: string;
  roster_evidence?: {
    provider: string;
    team: string | null;
    raw_status: string | null;
    active: boolean | null;
    fetched_at: string | null;
    nflverse?: {
      status: string;
      week: number;
      season: number;
      fetched_at: string;
    };
  }[];

  attributes_basis: string;
  sources: Source[];
}

const nbaColumns = [
  ["fantasy_points", "FPTS"],
  ["minutes", "MIN"],
  ["points", "PTS"],
  ["rebounds", "REB"],
  ["assists", "AST"],
  ["steals", "STL"],
  ["blocks", "BLK"],
  ["three_point_field_goals_made", "3PM"],
  ["field_goal_pct", "FG%"],
  ["free_throw_pct", "FT%"],
  ["turnovers", "TO"],
];
const nflColumns = [
  ["fantasy_points_ppr", "PPR"],
  ["passing_yards", "Pass YDS"],
  ["passing_tds", "Pass TD"],
  ["carries", "CAR"],
  ["rushing_yards", "Rush YDS"],
  ["rushing_tds", "Rush TD"],
  ["targets", "TAR"],
  ["receptions", "REC"],
  ["receiving_yards", "Rec YDS"],
  ["receiving_tds", "Rec TD"],
  ["fg_made", "FGM"],
];
const defenseColumns = [
  ["sacks", "Sacks"],
  ["interceptions", "INT"],
  ["defensive_tds", "Def TD"],
  ["special_teams_tds", "ST TD"],
  ["safeties", "Safety"],
  ["blocked_punts", "Punt BLK"],
  ["blocked_field_goals", "FG BLK"],
  ["scoreboard_points_against", "Score PA"],
];
const qbColumns = [
  ["fantasy_points_ppr", "PPR"],
  ["completions", "CMP"],
  ["attempts", "ATT"],
  ["passing_yards", "Pass YDS"],
  ["passing_tds", "Pass TD"],
  ["passing_interceptions", "INT"],
  ["carries", "CAR"],
  ["rushing_yards", "Rush YDS"],
  ["rushing_tds", "Rush TD"],
];
const kickerColumns = [
  ["fantasy_points_ppr", "PPR"],
  ["fg_made", "FGM"],
  ["fg_att", "FGA"],
  ["field_goal_pct", "FG%"],
  ["pat_made", "XPM"],
];
const formatStat = (value: number | null | undefined) =>
  value == null
    ? "—"
    : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
interface Page {
  items: Athlete[];
  total: number;
  limit: number;
  offset: number;
  coverage: string;
  source_status: {
    source: string;
    dataset: string;
    scope: string;
    freshness: string;
    last_successful_run: { ended_at: string | null } | null;
  }[];
}

function Details({
  player,
  onClose,
}: {
  player: Athlete;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const links = player.sources.flatMap((source) =>
    source.research ? [source.research] : [],
  );
  const ambiguous = new Set(links.map((link) => link.player)).size > 1;
  const research = ambiguous ? null : links[0];
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="game-dialog"
      aria-label="Discovered player details"
      onCancel={onClose}
    >
      <div className="dialog-content">
        <div className="section-heading">
          <h2>{player.name}</h2>
          <button className="button" onClick={onClose}>
            Close player
          </button>
        </div>
        <p className="profile-subtitle">
          {player.team ?? "Team unknown"} ·{" "}
          {player.position === "FB" ? "FB · Fullback" : player.position} ·{" "}
          {rosterLabel(player.roster_status, player.roster_freshness)}
          {player.roster_freshness === "stale" && " roster snapshot"}
        </p>
        {research && !player.season_stats && (
          <p className="coverage-note">
            No qualifying regular-season stats in the current season. The linked
            history may include older games or DNPs.
          </p>
        )}
        <details className="explanation">
          <summary>Identity and roster evidence</summary>
          <p>
            {player.sport} ·{" "}
            {player.resolution === "resolved"
              ? player.asset_type === "TEAM_DEFENSE"
                ? "Team defense / special teams"
                : "Canonical athlete"
              : "Unresolved source identity — not merged by name"}
          </p>
          <p>Searchable names: {player.aliases.join(", ")}</p>
          <p>
            {player.attributes_basis}. Last observed:{" "}
            {player.last_observed ?? "Unknown"}. Last game team:{" "}
            {player.last_observed_team ?? "Unknown"}.
          </p>
          <p>{rosterLabel(player.roster_status, player.roster_freshness)}</p>
          {player.roster_evidence?.map((e) => (
            <p key={e.provider}>
              {e.provider}: {e.team ?? "Team not provided"} ·{" "}
              {e.raw_status ?? "Status unavailable"} · Active{" "}
              {e.active == null ? "unknown" : String(e.active)} · Fetched{" "}
              {e.fetched_at
                ? new Date(e.fetched_at).toLocaleString()
                : "unknown"}
              {e.nflverse && (
                <>
                  <br />
                  nflverse {e.nflverse.season} week {e.nflverse.week}:{" "}
                  {e.nflverse.status} · Fetched{" "}
                  {new Date(e.nflverse.fetched_at).toLocaleString()}
                </>
              )}
            </p>
          ))}

          <ul>
            {player.sources.map((source) => (
              <li key={source.identity_id}>
                {source.provider}: {source.provider_player_id} —{" "}
                {source.provenance}
                {source.review_reason ? ` (${source.review_reason})` : ""}
              </li>
            ))}
          </ul>
        </details>
        {research ? (
          <GameLogExplorer
            embedded
            sport={player.sport}
            player={research.player}
            season={research.season ?? undefined}
            defense={player.asset_type === "TEAM_DEFENSE"}
            phase="REG"
          />
        ) : (
          <p className="coverage-note">
            {ambiguous
              ? "Multiple game-log IDs match this profile. Stats are hidden until the link is verified."
              : "No verified imported game logs are linked to this athlete."}{" "}
            This alone does not indicate inactivity or retirement.
          </p>
        )}
      </div>
    </dialog>
  );
}

export interface DiscoveryFilters {
  sport: Sport;
  assetType: string;
  q: string;
  team: string;
  position: string;
  pool: string;
  basis: "averages" | "stats";
  rosterStatus: string;
  resolution: string;
  offset: number;
  expanded: boolean;
  comparison: Pick<Athlete, "id" | "name">[];
}

export default function Discovery({
  initialFilters,
  onFilters,
}: {
  initialFilters?: DiscoveryFilters;
  onFilters?: (filters: DiscoveryFilters) => void;
} = {}) {
  const [sport, setSport] = useState<Sport>(initialFilters?.sport ?? "NFL");
  const [assetType, setAssetType] = useState(
    initialFilters?.assetType ?? "ATHLETE",
  );
  const [q, setQ] = useState(initialFilters?.q ?? "");
  const [team, setTeam] = useState(initialFilters?.team ?? "");
  const [position, setPosition] = useState(
    initialFilters?.position ?? "FANTASY",
  );
  const [pool, setPool] = useState(initialFilters?.pool ?? "ranked");
  const [basis, setBasis] = useState<"averages" | "stats">(
    initialFilters?.basis ?? "averages",
  );
  const [rosterStatus, setRosterStatus] = useState(
    initialFilters?.rosterStatus ?? "",
  );
  const [resolution, setResolution] = useState(
    initialFilters?.resolution ?? "all",
  );

  const [offset, setOffset] = useState(initialFilters?.offset ?? 0);
  const [expanded, setExpanded] = useState(initialFilters?.expanded ?? false);
  const [attempt, setAttempt] = useState(0);
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState(false);
  const [selected, setSelected] = useState<Athlete | null>(null);
  const [comparison, setComparison] = useState<DiscoveryFilters["comparison"]>(
    initialFilters?.comparison ?? [],
  );

  function removeSelection(id: string) {
    setComparison((items) => items.filter((item) => item.id !== id));
  }

  function comparisonCheckbox({ id, name }: Athlete) {
    const checked = comparison.some((item) => item.id === id);
    return (
      <label>
        <input
          type="checkbox"
          aria-label={`Compare ${name}`}
          checked={checked}
          disabled={!checked && comparison.length >= 4}
          onChange={() => {
            if (checked) removeSelection(id);
            else setComparison([...comparison, { id, name }]);
          }}
        />
      </label>
    );
  }

  useEffect(() => {
    onFilters?.({
      sport,
      assetType,
      q,
      team,
      position,
      pool,
      basis,
      rosterStatus,
      resolution,
      offset,
      expanded,
      comparison,
    });
  }, [
    onFilters,
    sport,
    assetType,
    q,
    team,
    position,
    pool,
    basis,
    rosterStatus,
    resolution,
    offset,
    expanded,
    comparison,
  ]);
  const params = new URLSearchParams({
    asset_type: assetType,
    q,
    team,
    position,
    resolution,
    roster_status: rosterStatus,
    sort: "performance",
    limit: "20",
    offset: String(offset),
    direction: "desc",
    current_only: String(pool !== "all" && !rosterStatus),
    ranked_only: String(pool === "ranked" && assetType !== "TEAM_DEFENSE"),
    include_stats: "true",
    stat_basis: basis,
  });
  if (sport) params.set("sport", sport);
  const search = params.toString();
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError(false);
    const timer = setTimeout(
      () =>
        getJson<Page>(`/api/v1/discovery/players?${search}`, controller.signal)
          .then((page) => {
            if (!controller.signal.aborted) setData(page);
          })
          .catch(() => {
            if (!controller.signal.aborted) setError(true);
          }),
      250,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [search, attempt]);
  function change(setter: (value: string) => void, value: string) {
    setter(value);
    setOffset(0);
  }
  function switchSport(next: Sport) {
    if (next !== sport || assetType === "TEAM_DEFENSE") setComparison([]);
    setSport(next);
    setAssetType("ATHLETE");
    setPosition(next === "NFL" ? "FANTASY" : "");
    setTeam("");
    setRosterStatus("");
    setPool("ranked");
    setOffset(0);
    setSelected(null);
  }
  let columns = nflColumns;
  if (sport === "NBA") columns = nbaColumns;
  else if (assetType === "TEAM_DEFENSE") columns = defenseColumns;
  else if (position === "QB") columns = qbColumns;
  else if (position === "K") columns = kickerColumns;
  else if (["RB", "FB", "WR", "TE"].includes(position)) {
    columns = nflColumns.filter(
      ([key]) => !["passing_yards", "passing_tds", "fg_made"].includes(key),
    );
  }
  const primary =
    sport === "NBA"
      ? "fantasy_points"
      : assetType === "TEAM_DEFENSE"
        ? "sacks"
        : "fantasy_points_ppr";
  const extraCount =
    Number(Boolean(rosterStatus)) + Number(resolution !== "all");
  const mobileCount =
    extraCount + Number(Boolean(team)) + Number(pool !== "ranked");
  const league = useLeagueResearch(sport);
  const visibleRows =
    data?.items.filter((player) =>
      league.matches(league.asset(player.canonical_id)),
    ) ?? [];
  return (
    <>
      <section className="page-heading">
        <div>
          <h1>Player discovery</h1>
          <p className="discovery-subtitle">
            Search players and team defenses by current-season performance.
          </p>
        </div>
        <button className="button" onClick={() => setAttempt((n) => n + 1)}>
          <Icon name="refresh" /> Reload discovery
        </button>
      </section>
      <LeagueControls
        league={league}
        count={data?.items.length ?? 0}
        visible={visibleRows.length}
      />
      <section className="catalog discovery" aria-label="Player discovery">
        <div className="discovery-tabs" aria-label="Sport">
          {(["NFL", "NBA"] as const).map((league) => (
            <button
              key={league}
              aria-pressed={sport === league}
              onClick={() => switchSport(league)}
            >
              <Icon name={league === "NBA" ? "nba" : "nfl"} />
              {league}
            </button>
          ))}
          <button
            className="filter-switch"
            aria-controls="discovery-filters extra-filters"
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            <Icon name="filters" />
            {expanded ? "Fewer filters" : "More filters"}
            {extraCount > 0 && (
              <span className="wide-count">({extraCount})</span>
            )}
            {mobileCount > 0 && (
              <span className="mobile-count">({mobileCount})</span>
            )}
          </button>
        </div>
        <div
          id="discovery-filters"
          className="research-filters discovery-filters"
          data-expanded={expanded}
        >
          <label className="research-search">
            Search names or aliases
            <span className="search-input">
              <Icon name="search" />
              <input
                value={q}
                placeholder={`Search ${sport} players`}
                maxLength={150}
                onChange={(e) => change(setQ, e.target.value)}
              />
            </span>
          </label>
          <label className="secondary-filter">
            Team abbreviation
            <TeamInput
              sport={sport}
              value={team}
              onChange={(v) => change(setTeam, v)}
            />
          </label>
          <label>
            Position
            <select
              value={position}
              onChange={(e) => {
                const type =
                  e.target.value === "D/ST" ? "TEAM_DEFENSE" : "ATHLETE";
                if (type !== assetType) setComparison([]);
                setAssetType(type);
                change(setPosition, e.target.value);
              }}
            >
              {sport === "NFL" ? (
                <option value="FANTASY">All fantasy positions</option>
              ) : (
                <option value="">All positions</option>
              )}
              <PositionOptions sport={sport} />
            </select>
          </label>
          <label className="secondary-filter">
            Player pool
            <select
              value={pool}
              onChange={(e) => {
                setPool(e.target.value);
                setRosterStatus("");
                setOffset(0);
              }}
            >
              <option value="ranked">Ranked players</option>
              <option value="current">Current pool</option>
              <option value="all">All historical players</option>
            </select>
          </label>
          <label>
            Stats
            <select
              value={basis}
              onChange={(e) => {
                setBasis(e.target.value as "averages" | "stats");
                setOffset(0);
              }}
            >
              <option value="averages">Per game</option>
              <option value="stats">Season totals</option>
            </select>
          </label>
        </div>
        <div id="extra-filters" hidden={!expanded}>
          <div className="research-filters">
            <label>
              Roster status
              <select
                value={rosterStatus}
                onChange={(e) => {
                  change(setRosterStatus, e.target.value);
                  if (e.target.value) setPool("all");
                }}
              >
                <option value="">All statuses</option>
                {Object.entries(rosterLabels).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Identity status
              <select
                value={resolution}
                onChange={(e) => change(setResolution, e.target.value)}
              >
                <option value="all">All identities</option>
                <option value="resolved">Canonical athletes</option>
                <option value="unresolved">Unresolved source identities</option>
              </select>
            </label>
          </div>
        </div>
        <details className="explanation">
          <summary>Pool and stat definitions</summary>
          <p className="discovery-coverage">
            Ranked players have a current-season score. Search by name or team
            to see a player's rank within the selected position. Choose Current
            pool to include unranked players. Current pool uses current-season
            records or fresh active roster evidence. Reported retired and
            free-agent players are excluded.
            {sport === "NBA" &&
              " NBA fantasy points = PTS + 1.2 REB + 1.5 AST + 3 STL + 3 BLK − TO. Positions use ESPN eligibility where available. Yahoo settings may differ."}
            {assetType === "TEAM_DEFENSE" &&
              " Ranked by sacks because league D/ST scoring is unavailable."}
            {" Stats cover regular-season "}
            {sport === "NBA" ? "played games" : "recorded logs"}; — means
            unavailable.
          </p>
        </details>
        {(comparison.length > 0 || visibleRows.length > 0) && (
          <div
            className="discovery-compare"
            role="group"
            aria-label="Comparison selections"
          >
            <span aria-live="polite">
              {comparison.length
                ? `${comparison.length} of 4 selected`
                : "Select 2–4 to compare"}
            </span>
            {comparison.map(({ id, name }) => (
              <button
                key={id}
                className="button"
                aria-label={`Remove ${name} from comparison`}
                onClick={() => removeSelection(id)}
              >
                {name} <span aria-hidden="true">×</span>
              </button>
            ))}
            {comparison.length >= 2 && (
              <a
                className="button primary"
                href={comparisonLink({ sport, assetType, comparison })}
              >
                <Icon name="compare" /> Compare ({comparison.length})
              </a>
            )}
          </div>
        )}
        {error ? (
          <div role="alert">
            Could not load player discovery.{" "}
            <button className="button" onClick={() => setAttempt((n) => n + 1)}>
              Retry discovery
            </button>
          </div>
        ) : !data ? (
          <p role="status">Loading player discovery…</p>
        ) : (
          <>
            <div className="discovery-result-bar" aria-live="polite">
              <strong>
                {data.total.toLocaleString()} {sport}{" "}
                {assetType === "TEAM_DEFENSE" ? "defenses" : "players"}
              </strong>
              <span>
                {basis === "averages" ? "Per game" : "Season totals"} ·{" "}
                {
                  data.items.find((item) => item.season_stats)?.season_stats
                    ?.season
                }{" "}
                regular season ·{" "}
                {sport === "NBA"
                  ? "NBA fantasy points"
                  : assetType === "TEAM_DEFENSE"
                    ? "Sacks"
                    : "PPR points"}
              </span>
            </div>
            {!data.items.length ? (
              <p className="table-state">No players match these filters.</p>
            ) : (
              <div className="table-scroll">
                <table className="research-table discovery-table">
                  <caption className="sr-only">Discovered players</caption>
                  <thead>
                    <tr>
                      <th>Player</th>
                      {assetType !== "TEAM_DEFENSE" && <th>Roster</th>}
                      <th>{sport === "NBA" ? "GP" : "Logs"}</th>
                      {columns.map(([key, label]) => (
                        <th
                          key={key}
                          className={key === primary ? "ppr-value" : ""}
                          aria-sort={key === primary ? "descending" : undefined}
                        >
                          {key === primary && (
                            <span aria-hidden="true">↓ </span>
                          )}
                          {label}
                        </th>
                      ))}
                      <th>Last seen</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visibleRows.map((player) => (
                      <tr key={player.id}>
                        <td>
                          <div className="discovery-player">
                            {comparisonCheckbox(player)}
                            <PlayerButton
                              name={player.name}
                              rank={player.rank}
                              position={player.position}
                              team={player.team}
                              onClick={() => setSelected(player)}
                            />
                          </div>
                          <LeagueBadge
                            badge={league.asset(player.canonical_id)}
                          />
                        </td>
                        {assetType !== "TEAM_DEFENSE" && (
                          <td>
                            <small
                              className="muted"
                              title={rosterLabel(
                                player.roster_status,
                                player.roster_freshness,
                              )}
                            >
                              {player.roster_status === "unknown" ||
                              !player.roster_status
                                ? "Unverified"
                                : player.roster_status === "team_reported" &&
                                    player.roster_freshness === "stale"
                                  ? "Stale team"
                                  : rosterLabel(
                                      player.roster_status,
                                      player.roster_freshness,
                                    )}
                            </small>
                          </td>
                        )}
                        <td>{formatStat(player.season_stats?.logs)}</td>
                        {columns.map(([key]) => (
                          <td
                            key={key}
                            className={
                              key === primary ? "ppr-value" : undefined
                            }
                          >
                            {formatStat(
                              key.endsWith("_pct")
                                ? player.season_stats?.rates[key]?.value
                                : player.season_stats?.[basis][key],
                            )}
                          </td>
                        ))}
                        <td>
                          {player.last_observed ??
                            player.season_stats?.period_end ??
                            "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="pagination">
              <button
                className="button"
                disabled={!offset}
                onClick={() => setOffset((n) => Math.max(0, n - 20))}
              >
                Previous players
              </button>
              <span>
                {data.total ? offset + 1 : 0}–{offset + data.items.length} of{" "}
                {data.total}
              </span>
              <button
                className="button"
                disabled={offset + 20 >= data.total}
                onClick={() => setOffset((n) => n + 20)}
              >
                Next players
              </button>
            </div>
            <p className="fine-print">{data.coverage}</p>
            <details>
              <summary>Source coverage and refresh times</summary>
              {data.source_status.length ? (
                <ul>
                  {data.source_status.map((s) => (
                    <li key={`${s.source}:${s.dataset}:${s.scope}`}>
                      {s.source} {s.dataset} / {s.scope}: {s.freshness}; last
                      successful refresh{" "}
                      {s.last_successful_run?.ended_at
                        ? new Date(
                            s.last_successful_run.ended_at,
                          ).toLocaleString()
                        : "Unknown"}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>
                  No successful imports recorded. Source freshness is unknown.
                </p>
              )}
            </details>
          </>
        )}
      </section>
      {selected && (
        <Details player={selected} onClose={() => setSelected(null)} />
      )}
    </>
  );
}
