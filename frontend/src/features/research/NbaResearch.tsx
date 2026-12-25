import { LeagueBadge, LeagueControls } from "./league/LeagueContext";
import { useLeagueResearch } from "./league/useLeagueResearch";
import { DateRange, PositionOptions } from "../../shared/PlayerFilters";
import { Icon, MobileFilters, PlayerButton } from "../../shared/SportsUI";
import GameLogExplorer from "../../shared/GameLogExplorer";
import { useEffect, useRef, useState } from "react";
import {
  advancedEvidence,
  advancedValue,
  getJson,
  type AdvancedMetric,
} from "../../shared/api";

type Stats = Record<string, number | null>;
interface Summary {
  espn_id: string;
  name: string;
  team: string;
  position: string;
  logs: number;
  stats: Stats;
  averages: Stats;
  advanced_metrics?: Record<string, AdvancedMetric>;
  short_sample: boolean;
  period_start: string | null;
  period_end: string | null;
  rates: Record<
    string,
    {
      value: number | null;
      numerator: number | null;
      denominator: number | null;
    }
  >;
}
interface Status {
  supported_seasons: number[];
  season: number;
  latest_game_day: string | null;
  last_successful_run: {
    ended_at: string | null;
    rows_skipped?: number;
  } | null;
  latest_run: { effective_status: string } | null;
}
const columns = [
  ["fantasy_points", "FPTS"],
  ["minutes", "MIN"],
  ["points", "PTS"],
  ["rebounds", "REB"],
  ["assists", "AST"],
  ["steals", "STL"],
  ["blocks", "BLK"],
  ["turnovers", "TO"],
  ["three_point_field_goals_made", "3PM"],
];
const advancedColumns = [
  ["fantasy_points", "FPTS"],
  ["points", "PTS"],
  ["effective_fg_pct", "eFG%"],
  ["true_shooting_pct", "TS%"],
  ["points_per_36", "PTS/36"],
  ["assist_turnover_ratio", "AST/TO"],
  ["start_rate", "Start %"],
  ["points_stddev", "PTS SD"],
  ["minutes_stddev", "MIN SD"],
];
const value = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
const seasonLabel = (n: number) => `${n}–${String(n + 1).slice(-2)}`;

export default function NbaResearch() {
  const [season, setSeason] = useState<number>();
  const [status, setStatus] = useState<Status | null>(null);
  const [kind, setKind] = useState("REG");
  const [windowName, setWindowName] = useState("season");
  const [basis, setBasis] = useState("averages");
  const [query, setQuery] = useState("");
  const [position, setPosition] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const [sort, setSort] = useState("fantasy_points");
  const [advanced, setAdvanced] = useState(false);
  const visibleColumns = advanced ? advancedColumns : columns;
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState<{ items: Summary[]; total: number } | null>(
    null,
  );
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    if (selected) dialog.current?.showModal();
  }, [selected]);
  const [error, setError] = useState("");
  const [refreshError, setRefreshError] = useState("");

  const [refreshing, setRefreshing] = useState(false);
  const params = new URLSearchParams({
    season_type: kind,
    window: windowName,
    basis,
    q: query,
    position,
    sort,
    offset: String(offset),
    limit: "20",
  });
  if (season) params.set("season", String(season));
  if (from) params.set("date_from", from);
  if (through) params.set("date_to", through);
  const search = params.toString();
  const invalid = !!(from && through && from > through);

  useEffect(() => {
    const controller = new AbortController();
    getJson<Status>(
      `/api/v1/nba/status${season ? `?season=${season}` : ""}`,
      controller.signal,
    )
      .then(setStatus)
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Could not load refresh status.");
      });
    return () => controller.abort();
  }, [season, revision]);
  useEffect(() => {
    const controller = new AbortController();
    setPage(null);
    setError("");
    if (invalid) return () => controller.abort();
    const timer = setTimeout(() => {
      getJson<{ items: Summary[]; total: number }>(
        `/api/v1/nba/players?${search}`,
        controller.signal,
      )
        .then(setPage)
        .catch(() => {
          if (!controller.signal.aborted)
            setError("Could not load NBA statistics. Try again.");
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [search, revision, invalid]);
  async function refresh() {
    setRefreshing(true);
    setRefreshError("");
    try {
      const response = await fetch(
        `/api/v1/nba/refresh${season ? `?season=${season}` : ""}`,
        { method: "POST", headers: { "X-RosterIQ-Refresh": "1" } },
      );
      if (!response.ok)
        throw new Error(
          response.status === 429
            ? "Wait one minute before refreshing again."
            : response.status === 409
              ? "A refresh is already running."
              : "Refresh failed. Previous data is retained.",
        );
    } catch (e) {
      setRefreshError(e instanceof Error ? e.message : "Refresh failed.");
    } finally {
      setRefreshing(false);
      setRevision((n) => n + 1);
    }
  }

  const league = useLeagueResearch("NBA", season ?? status?.season);
  const visibleRows =
    page?.items.filter((row) =>
      league.matches(league.statistical(row.espn_id)),
    ) ?? [];
  return (
    <section className="research-page" aria-label="NBA research">
      <div className="page-heading research-heading">
        <div>
          <h1>NBA research</h1>
          <a className="trend-entry" href="#trends-nba">
            Explore rising & falling players ↗
          </a>
        </div>
        <button
          className="button primary"
          disabled={refreshing}
          onClick={() => void refresh()}
        >
          {refreshing ? (
            "Refreshing…"
          ) : (
            <>
              <Icon name="refresh" />
              Force refresh
            </>
          )}
        </button>
      </div>
      <p className="freshness-bar" role="status">
        Last refreshed:{" "}
        {status?.last_successful_run?.ended_at
          ? new Date(status.last_successful_run.ended_at).toLocaleString()
          : "Never"}{" "}
        · Latest game: {status?.latest_game_day ?? "No imported games"} · Latest
        attempt: {status?.latest_run?.effective_status ?? "None"}
      </p>
      {!!status?.last_successful_run?.rows_skipped && (
        <p className="research-note">
          Source coverage: {status.last_successful_run.rows_skipped} rows
          excluded because they had no athlete ID or were outside regular
          season/postseason. These are not assigned to players or treated as
          zero.
        </p>
      )}
      <LeagueControls
        league={league}
        count={page?.items.length ?? 0}
        visible={visibleRows.length}
      />
      <div className="catalog nba-board">
        <div className="research-filters">
          <label>
            Season
            <select
              value={season ?? status?.season ?? ""}
              disabled={refreshing}
              onChange={(e) => {
                setSeason(Number(e.target.value));
                setOffset(0);
                setStatus(null);
                setFrom("");
                setThrough("");
              }}
            >
              {status?.supported_seasons.map((n) => (
                <option key={n} value={n}>
                  {seasonLabel(n)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Phase
            <select
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                setOffset(0);
              }}
            >
              <option value="REG">Regular season</option>
              <option value="POST">Postseason</option>
            </select>
          </label>
          <label>
            Search players
            <input
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setOffset(0);
              }}
              placeholder="Player name"
            />
          </label>
          <label>
            Position
            <select
              value={position}
              onChange={(e) => {
                setPosition(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All positions</option>
              <PositionOptions sport="NBA" />
            </select>
          </label>
          <label>
            Statistics
            <select
              aria-label="Statistics"
              value={advanced ? "advanced" : "box"}
              onChange={(e) => {
                setAdvanced(e.target.value === "advanced");
                setSort("fantasy_points");
                setOffset(0);
              }}
            >
              <option value="box">Box score</option>
              <option value="advanced">Advanced</option>
            </select>
          </label>
          <MobileFilters
            active={
              windowName !== "season" ||
              basis !== "averages" ||
              Boolean(from || through)
            }
          >
            {" "}
            <label>
              Window
              <select
                value={windowName}
                onChange={(e) => {
                  setWindowName(e.target.value);
                  setOffset(0);
                }}
              >
                <option value="season">Season</option>
                <option value="last3">Last 3 played games</option>
                <option value="last5">Last 5 played games</option>
              </select>
            </label>
            <label>
              Values
              <select
                value={basis}
                onChange={(e) => {
                  setBasis(e.target.value);
                  setOffset(0);
                }}
              >
                <option value="averages">Per played game</option>
                <option value="totals">Totals</option>
              </select>
            </label>
            <DateRange
              from={from}
              through={through}
              latest={status?.latest_game_day}
              onChange={(a, b) => {
                setFrom(a);
                setThrough(b);
                setOffset(0);
              }}
            />
          </MobileFilters>
        </div>
        <details className="explanation">
          <summary>How these stats are calculated</summary>
          <p className="research-note">
            FPTS = PTS + 1.2 REB + 1.5 AST + 3 STL + 3 BLK − TO. Position
            filters include secondary ESPN slots. A broad G or F means only the
            box-score role is available. Dates are inclusive. Averages use
            records explicitly marked played; DNP and unknown participation are
            excluded. Missing values display —. Shooting percentages use total
            makes / total attempts.
          </p>
        </details>
        {invalid && <p role="alert">Start date must not be after end date.</p>}
        {error && <p role="alert">{error}</p>}
        {refreshError && <p role="alert">{refreshError}</p>}
        {!page && !error && !invalid && (
          <p role="status">Loading NBA statistics…</p>
        )}
        {page && (
          <>
            <p className="result-meta">
              {page.total} players ·{" "}
              {basis === "averages" ? "Per played game" : "Totals"}
            </p>
            <div className="table-scroll">
              <table className="research-table leaders">
                <thead>
                  <tr>
                    <th>Player</th>
                    <th>GP</th>
                    {visibleColumns.map(([key, label]) => (
                      <th
                        key={key}
                        aria-sort={sort === key ? "descending" : "none"}
                      >
                        <button
                          onClick={() => {
                            setSort(key);
                            setOffset(0);
                          }}
                        >
                          {sort === key && <span aria-hidden="true">↓ </span>}
                          {label}
                        </button>
                      </th>
                    ))}
                    <th>FG%</th>
                    <th>FT%</th>
                    <th>3P%</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleRows.map((row) => (
                    <tr key={row.espn_id}>
                      <td>
                        <PlayerButton
                          name={row.name}
                          team={row.team}
                          position={row.position}
                          onClick={() => setSelected(row.espn_id)}
                        />
                        <LeagueBadge badge={league.statistical(row.espn_id)} />
                      </td>
                      <td title={`${row.period_start} to ${row.period_end}`}>
                        {row.logs}
                        {row.short_sample && (
                          <span className="sample-badge">Short sample</span>
                        )}
                      </td>
                      {visibleColumns.map(([key]) => (
                        <td
                          key={key}
                          className={key === sort ? "ppr-value" : ""}
                          title={
                            row.advanced_metrics?.[key]
                              ? advancedEvidence(row.advanced_metrics[key])
                              : undefined
                          }
                        >
                          {key in (row.advanced_metrics ?? {})
                            ? advancedValue(row.advanced_metrics?.[key])
                            : value(
                                (basis === "averages"
                                  ? row.averages
                                  : row.stats)[key],
                              )}
                        </td>
                      ))}
                      {[
                        "field_goal_pct",
                        "free_throw_pct",
                        "three_point_pct",
                      ].map((key) => (
                        <td
                          key={key}
                          title={`${row.rates[key]?.numerator ?? "?"} makes / ${row.rates[key]?.denominator ?? "?"} attempts`}
                        >
                          {value(row.rates[key]?.value)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {page.total === 0 && (
              <p>
                No matching imported NBA games. Choose a season and refresh to
                import it.
              </p>
            )}
            <div className="pagination">
              <button
                className="button"
                disabled={!offset}
                onClick={() => setOffset((n) => Math.max(0, n - 20))}
              >
                Previous
              </button>
              <span>
                {page.total ? offset + 1 : 0}–
                {Math.min(offset + 20, page.total)} of {page.total}
              </span>
              <button
                className="button"
                disabled={offset + 20 >= page.total}
                onClick={() => setOffset((n) => n + 20)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </div>
      {selected && (
        <dialog
          ref={dialog}
          className="game-dialog"
          aria-label="NBA player details"
          onCancel={() => setSelected(null)}
          onClick={(e) => {
            if (e.target === e.currentTarget) setSelected(null);
          }}
        >
          <section aria-label="NBA game logs" className="dialog-content">
            <button className="button" onClick={() => setSelected(null)}>
              Close game logs
            </button>
            <GameLogExplorer
              key={[selected, season, kind, windowName, from, through].join(
                ":",
              )}
              sport="NBA"
              player={selected}
              season={season}
              phase={kind}
              history={windowName}
              dateFrom={from}
              dateTo={through}
              revision={revision}
            />
          </section>
        </dialog>
      )}
      <p className="research-note">
        Source:{" "}
        <a href="https://github.com/sportsdataverse/hoopR-nba-data">
          SportsDataverse / hoopR
        </a>
        , upstream ESPN.{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
        RosterIQ normalizes seasons, filters history, and calculates summaries.
        No custom league scoring or projections.
      </p>
    </section>
  );
}
