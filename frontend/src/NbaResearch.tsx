import { useEffect, useState } from "react";
import { getJson } from "./api";

type Stats = Record<string, number | null>;
interface Summary {
  espn_id: string;
  name: string;
  team: string;
  position: string;
  logs: number;
  stats: Stats;
  averages: Stats;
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
interface Logs {
  name: string;
  summary: Summary;
  items: {
    game_id: string;
    gameday: string;
    team: string;
    opponent: string;
    did_not_play: boolean | null;
    starter: boolean | null;
    reason: string | null;
    stats: Stats;
  }[];
}
const columns = [
  ["minutes", "MIN"],
  ["points", "PTS"],
  ["rebounds", "REB"],
  ["assists", "AST"],
  ["steals", "STL"],
  ["blocks", "BLK"],
  ["turnovers", "TO"],
  ["three_point_field_goals_made", "3PM"],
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
  const [sort, setSort] = useState("points");
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState<{ items: Summary[]; total: number } | null>(
    null,
  );
  const [selected, setSelected] = useState<string | null>(null);
  const [logs, setLogs] = useState<Logs | null>(null);
  const [error, setError] = useState("");
  const [refreshError, setRefreshError] = useState("");
  const [logError, setLogError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const params = new URLSearchParams({
    season_type: kind,
    window: windowName,
    basis,
    q: query,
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
  useEffect(() => {
    const controller = new AbortController();
    setLogs(null);
    setLogError("");
    if (selected && !invalid)
      getJson<Logs>(
        `/api/v1/nba/players/${encodeURIComponent(selected)}/games?${search}`,
        controller.signal,
      )
        .then(setLogs)
        .catch(() => {
          if (!controller.signal.aborted)
            setLogError("Could not load game logs.");
        });
    return () => controller.abort();
  }, [selected, search, revision, invalid]);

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

  return (
    <section className="research-page" aria-label="NBA research">
      <div className="page-heading research-heading">
        <div>
          <p className="eyebrow">NBA RESEARCH</p>
          <h1>Numbers behind the game</h1>
          <a className="trend-entry" href="#trends-nba">
            Explore rising & falling players ↗
          </a>
          <p>Box scores, shooting efficiency, and recent performance.</p>
        </div>
        <button
          className="button primary"
          disabled={refreshing}
          onClick={() => void refresh()}
        >
          {refreshing ? "Refreshing…" : "Force refresh"}
        </button>
      </div>
      <p role="status">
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
        <label>
          From date
          <input
            type="date"
            value={from}
            onChange={(e) => {
              setFrom(e.target.value);
              setOffset(0);
            }}
          />
        </label>
        <label>
          Through date
          <input
            type="date"
            value={through}
            onChange={(e) => {
              setThrough(e.target.value);
              setOffset(0);
            }}
          />
        </label>
      </div>
      <p className="research-note">
        Dates are inclusive. Averages use records explicitly marked played; DNP
        and unknown participation are excluded. Missing values display —.
        Shooting percentages use total makes / total attempts.
      </p>
      {invalid && <p role="alert">Start date must not be after end date.</p>}
      {error && <p role="alert">{error}</p>}
      {refreshError && <p role="alert">{refreshError}</p>}
      {!page && !error && !invalid && (
        <p role="status">Loading NBA statistics…</p>
      )}
      {page && (
        <>
          <p>
            {page.total} players ·{" "}
            {basis === "averages" ? "Per played game" : "Totals"}
          </p>
          <div className="table-scroll">
            <table className="research-table">
              <thead>
                <tr>
                  <th>Player</th>
                  <th>GP</th>
                  {columns.map(([key, label]) => (
                    <th key={key}>
                      <button
                        onClick={() => {
                          setSort(key);
                          setOffset(0);
                        }}
                      >
                        {label}
                        {sort === key ? " ↓" : ""}
                      </button>
                    </th>
                  ))}
                  <th>FG%</th>
                  <th>FT%</th>
                  <th>3P%</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((row) => (
                  <tr key={row.espn_id}>
                    <td>
                      <button
                        className="player-name"
                        onClick={() => setSelected(row.espn_id)}
                      >
                        {row.name}
                      </button>
                      <small>
                        {row.team} · {row.position}
                      </small>
                    </td>
                    <td title={`${row.period_start} to ${row.period_end}`}>
                      {row.logs}
                      {row.short_sample && (
                        <span className="sample-badge">Short sample</span>
                      )}
                    </td>
                    {columns.map(([key]) => (
                      <td key={key}>
                        {value(
                          (basis === "averages" ? row.averages : row.stats)[
                            key
                          ],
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
              disabled={!offset}
              onClick={() => setOffset((n) => Math.max(0, n - 20))}
            >
              Previous
            </button>
            <span>
              {offset + 1}–{Math.min(offset + 20, page.total)} of {page.total}
            </span>
            <button
              disabled={offset + 20 >= page.total}
              onClick={() => setOffset((n) => n + 20)}
            >
              Next
            </button>
          </div>
        </>
      )}
      {selected && (
        <section aria-label="NBA game logs" className="history-explanation">
          <button onClick={() => setSelected(null)}>Close game logs</button>
          {logError && <p role="alert">{logError}</p>}
          {!logs && !logError && !invalid && (
            <p role="status">Loading game logs…</p>
          )}
          {logs && (
            <>
              <h2>{logs.name}</h2>
              <p>
                {logs.summary.logs} played records ·{" "}
                {logs.summary.period_start ?? "—"} through{" "}
                {logs.summary.period_end ?? "—"}. Full-season logs include
                explicit DNPs; recent windows show played games only.
              </p>
              <div className="table-scroll">
                <table className="research-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Opponent</th>
                      <th>Participation</th>
                      {columns.map(([key, label]) => (
                        <th key={key}>{label}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {logs.items.map((log) => (
                      <tr key={log.game_id}>
                        <td>{log.gameday}</td>
                        <td>
                          {log.team} vs {log.opponent}
                        </td>
                        <td>
                          {log.did_not_play === true
                            ? `DNP${log.reason ? `: ${log.reason}` : ""}`
                            : log.did_not_play === false
                              ? log.starter
                                ? "Starter"
                                : "Played"
                              : "Unknown"}
                        </td>
                        {columns.map(([key]) => (
                          <td key={key}>{value(log.stats[key])}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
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
