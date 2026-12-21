import GameLogExplorer from "./GameLogExplorer";
import { useEffect, useRef, useState } from "react";
import {
  advancedEvidence,
  advancedValue,
  getJson,
  type AdvancedMetric,
  type OpportunityShare,
} from "./api";

type Stats = Record<string, number | null>;
interface Aggregation {
  logs: number;
  stats: Stats;
  averages: Stats;
  opportunity_shares?: Record<string, OpportunityShare>;
  advanced_metrics?: Record<string, AdvancedMetric>;
  coverage: Record<
    string,
    { observed: number; expected: number; missing: number }
  >;
  period_start: string | null;
  period_end: string | null;
  short_sample: boolean;
  requested_logs: number | null;
  rates: Record<
    string,
    {
      value: number | null;
      numerator: number | null;
      denominator: number | null;
      definition: string;
    }
  >;
}
interface Run {
  ended_at: string | null;
  fetched_at: string | null;
  effective_status: string;
}
interface Status {
  season: number;
  supported_seasons: number[];
  freshness: string;
  latest_game_day?: string | null;
  last_successful_run: Run | null;
  latest_run: Run | null;
  team_opportunity_coverage?: {
    team_game_logs: number;
    known_counts: Record<string, number>;
  };
}
interface Summary extends Aggregation {
  gsis_id: string;
  name: string;
  team: string;
  position: string;
  logs: number;
  stats: Stats;
}
interface Page {
  items: Summary[];
  total: number;
}
const columns = [
  ["fantasy_points_ppr", "PPR"],
  ["target_share", "Target Share %"],
  ["carry_share", "Carry Share %"],
  ["pass_attempt_share", "Pass Share %"],
  ["passing_yards", "Pass YDS"],
  ["passing_tds", "Pass TD"],
  ["passing_interceptions", "INT"],
  ["carries", "CAR"],
  ["rushing_yards", "Rush YDS"],
  ["rushing_tds", "Rush TD"],
  ["targets", "TGT"],
  ["receptions", "REC"],
  ["receiving_yards", "Rec YDS"],
  ["receiving_tds", "Rec TD"],
  ["fg_made", "FGM"],
] as const;
const defenseColumns = [
  ["sacks", "Sacks"],
  ["interceptions", "INT"],
  ["defensive_tds", "Def TD"],
  ["special_teams_tds", "ST TD"],
  ["safeties", "Safeties"],
  ["blocked_punts", "Punt BLK"],
  ["blocked_field_goals", "FG BLK"],
  ["blocked_extra_points", "XP BLK"],
  ["scoreboard_points_against", "Scoreboard PA"],
] as const;
const advancedColumns = [
  ["fantasy_points_ppr", "PPR"],
  ["target_share", "Target Share %"],
  ["carry_share", "Carry Share %"],
  ["pass_attempt_share", "Pass Share %"],
  ["passing_yards_per_attempt", "Pass Y/A"],
  ["rushing_yards_per_carry", "Rush Y/C"],
  ["receiving_yards_per_target", "Rec Y/T"],
  ["receiving_yards_per_reception", "Rec Y/R"],
  ["opportunities_per_game", "Opp/G"],
  ["fantasy_points_ppr_stddev", "PPR SD"],
] as const;
const advancedDefenseColumns = [
  ["sacks", "Sacks"],
  ["interceptions", "INT"],
  ["sacks_stddev", "Sacks SD"],
  ["interceptions_stddev", "INT SD"],
] as const;
const value = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
const timestamp = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString() : "Never";

export function GameLogs({
  gsis,
  season,
  kind,
  revision = 0,
  history = "season",
  dateFrom = "",
  dateTo = "",
  defense = false,
}: {
  defense?: boolean;
  gsis: string;
  season?: number;
  kind: string;
  revision?: number;
  history?: string;
  dateFrom?: string;
  dateTo?: string;
}) {
  return (
    <GameLogExplorer
      key={[gsis, season, kind, history, dateFrom, dateTo].join(":")}
      defense={defense}
      sport="NFL"
      player={gsis}
      season={season}
      phase={kind}
      revision={revision}
      history={history}
      dateFrom={dateFrom}
      dateTo={dateTo}
    />
  );
}
function LogDialog({
  gsis,
  season,
  kind,
  revision,
  close,
  defense,
  history,
  dateFrom,
  dateTo,
}: {
  gsis: string;
  season: number;
  kind: string;
  revision: number;
  close: () => void;
  defense: boolean;
  history: string;
  dateFrom: string;
  dateTo: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      className="game-dialog"
      ref={dialog}
      aria-label="NFL game logs"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="dialog-content">
        <div className="section-heading">
          <span className="eyebrow">PLAYER RESEARCH</span>
          <button
            className="icon-button"
            onClick={close}
            aria-label="Close game logs"
          >
            ×
          </button>
        </div>
        <GameLogs
          defense={defense}
          gsis={gsis}
          season={season}
          kind={kind}
          revision={revision}
          history={history}
          dateFrom={dateFrom}
          dateTo={dateTo}
        />
      </div>
    </dialog>
  );
}

export default function NflResearch() {
  const [position, setPosition] = useState("");
  const defense = position === "D/ST";
  const endpoint = defense ? "/api/v1/nfl/defenses" : "/api/v1/nfl";
  const [advanced, setAdvanced] = useState(false);
  const visibleColumns = defense
    ? advanced
      ? advancedDefenseColumns
      : defenseColumns
    : advanced
      ? advancedColumns
      : columns;
  const [season, setSeason] = useState<number | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [kind, setKind] = useState("REG");
  const [history, setHistory] = useState("season");
  const [basis, setBasis] = useState("totals");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [query, setQuery] = useState("");
  const [input, setInput] = useState("");
  const [sort, setSort] = useState("fantasy_points_ppr");
  const [direction, setDirection] = useState("desc");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState("");
  const [statusError, setStatusError] = useState(false);
  const [refreshError, setRefreshError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(input.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [input]);
  useEffect(() => {
    const controller = new AbortController();
    setStatus(null);
    setStatusError(false);
    getJson<Status>(
      `${endpoint}/status${season ? `?season=${season}` : ""}`,
      controller.signal,
    )
      .then((data) => {
        setStatus(data);
        if (season === null) setSeason(data.season);
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatusError(true);
      });
    return () => controller.abort();
  }, [season, revision, endpoint]);
  useEffect(() => {
    if (season === null) return;
    const controller = new AbortController();
    setPage(null);
    setError("");
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setError("Start date must not be after end date.");
      return () => controller.abort();
    }
    const params = new URLSearchParams({
      season: String(season),
      season_type: kind,
      position,
      q: query,
      sort,
      direction,
      limit: "20",
      offset: String(offset),
      window: history,
      basis,
    });
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    getJson<Page>(
      `${endpoint}${defense ? "" : "/players"}?${params}`,
      controller.signal,
    )
      .then((data) => {
        if (!controller.signal.aborted)
          setPage(
            defense
              ? {
                  ...data,
                  items: data.items.map((row) => ({
                    ...row,
                    gsis_id: row.team,
                    position: "D/ST",
                  })),
                }
              : data,
          );
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Couldn’t load NFL stats. Please retry.");
      });
    return () => controller.abort();
  }, [
    season,
    kind,
    position,
    endpoint,
    defense,
    query,
    sort,
    direction,
    offset,
    revision,
    history,
    basis,
    dateFrom,
    dateTo,
  ]);

  const refresh = async () => {
    if (season === null || busy) return;
    setBusy(true);
    setRefreshError("");
    setNotice("");
    try {
      const response = await fetch(`${endpoint}/refresh?season=${season}`, {
        method: "POST",
        headers: { "X-RosterIQ-Refresh": "1", Accept: "application/json" },
      });
      if (!response.ok) {
        const message =
          response.status === 409
            ? "A refresh is already running. Try again shortly."
            : response.status === 429
              ? "Please wait one minute between refresh attempts."
              : "Refresh failed. Your previously imported data is still available.";
        throw new Error(message);
      }
      const result = (await response.json()) as {
        game_logs: number;
        excluded_rows?: number;
      };
      setNotice(
        `Refresh complete. ${result.game_logs.toLocaleString()} game logs imported.${result.excluded_rows ? ` ${result.excluded_rows} source rows without player IDs were excluded.` : ""}`,
      );
      setRevision((v) => v + 1);
    } catch (e) {
      setRefreshError(
        e instanceof Error ? e.message : "Refresh failed. Try again.",
      );
      try {
        const latest = await getJson<Status>(
          `${endpoint}/status?season=${season}`,
        );
        if (
          latest.last_successful_run?.ended_at !==
          status?.last_successful_run?.ended_at
        ) {
          setRevision((v) => v + 1);
        } else {
          setStatus(latest);
        }
      } catch {
        // Keep the visible snapshot and its last known successful refresh.
      }
    } finally {
      setBusy(false);
    }
  };
  const order = (key: string) => {
    setSort(key);
    setDirection(sort === key && direction === "desc" ? "asc" : "desc");
    setOffset(0);
  };
  const changeSeason = (value: number) => {
    setSeason(value);
    setOffset(0);
    setSelected(null);
    setNotice("");
    setRefreshError("");
  };

  return (
    <>
      <section className="page-heading research-heading">
        <div>
          <p className="eyebrow">NFL · PLAYER INTELLIGENCE</p>
          <h1>Find your next edge.</h1>
          <a className="trend-entry" href="#trends-nfl">
            Explore rising & falling players ↗
          </a>
          <p className="intro">
            Season production. Weekly opportunity. Every game in context.
          </p>
        </div>
        <button
          className="button primary"
          disabled={busy || season === null}
          onClick={() => void refresh()}
        >
          {busy ? (
            <>
              <span className="spinner" /> Refreshing…
            </>
          ) : (
            "↻ Force refresh NFL data"
          )}
        </button>
      </section>
      <section className="freshness-bar" aria-label="Data freshness">
        <span className={`freshness-dot ${status?.freshness || "unknown"}`} />
        <div>
          <strong>
            Last successful refresh:{" "}
            {status
              ? timestamp(status.last_successful_run?.ended_at)
              : "Checking…"}
          </strong>
          <p>
            {statusError
              ? "Refresh status unavailable."
              : status
                ? `Source fetched: ${timestamp(status.last_successful_run?.fetched_at)} · ${status.freshness}${status.latest_game_day ? ` · Latest game in feed: ${status.latest_game_day}` : ""}`
                : "Checking refresh status…"}
          </p>
        </div>
        <span className="source-label">NFLVERSE / NFLDATA</span>
      </section>
      {busy && (
        <p role="status" className="notice">
          Fetching the selected season. Existing data stays available until the
          import completes.
        </p>
      )}
      {!busy && status?.latest_run?.effective_status === "running" && (
        <p role="status" className="notice">
          A refresh was started in another request. Reload this view shortly to
          see its result.
        </p>
      )}
      {notice && (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {refreshError && (
        <p role="alert" className="error-note">
          {refreshError}
        </p>
      )}
      {status?.latest_run?.effective_status === "failed" && !refreshError && (
        <p className="error-note">
          The last refresh attempt failed. Showing the last successful import.
        </p>
      )}
      <section
        className="catalog research-catalog"
        aria-label="NFL season statistics"
      >
        <div className="catalog-title">
          <div>
            <h2>
              Season leaders{" "}
              <span className="small-badge">{season || "NFL"}</span>
            </h2>
            <p>
              Select {defense ? "a team defense" : "a player"} to explore weekly
              game logs.
            </p>
          </div>
        </div>
        <div className="research-filters">
          <label>
            Season
            <select
              aria-label="NFL season"
              value={season || ""}
              disabled={busy || !status}
              onChange={(e) => changeSeason(Number(e.target.value))}
            >
              {!status && (
                <option value={season || ""}>{season || "Loading…"}</option>
              )}
              {status?.supported_seasons.map((s) => (
                <option key={s} value={s}>
                  {s}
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
            Position
            <select
              value={position}
              disabled={busy}
              onChange={(e) => {
                const next = e.target.value;
                if ((next === "D/ST") !== defense) {
                  setSort(next === "D/ST" ? "sacks" : "fantasy_points_ppr");
                  setDirection("desc");
                  setSelected(null);
                  setPage(null);
                  setNotice("");
                  setRefreshError("");
                }
                setPosition(next);
                setOffset(0);
              }}
            >
              <option value="">All fantasy positions</option>
              {["QB", "RB", "WR", "TE", "FB", "K", "D/ST"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
          <label className="research-search">
            Find a player
            <input
              aria-label="Search NFL statistics"
              placeholder="Search by name…"
              maxLength={150}
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
          </label>
        </div>
        <div
          className="research-filters"
          aria-label="Historical window controls"
        >
          <label>
            Window
            <select
              value={history}
              onChange={(e) => {
                setHistory(e.target.value);
                setOffset(0);
              }}
            >
              <option value="season">All recorded games</option>
              <option value="last3">Last 3 recorded games</option>
              <option value="last5">Last 5 recorded games</option>
            </select>
          </label>
          <label>
            Statistics
            <select
              aria-label="Statistics"
              value={advanced ? "advanced" : "box"}
              onChange={(e) => {
                setAdvanced(e.target.value === "advanced");
                setSort(defense ? "sacks" : "fantasy_points_ppr");
                setDirection("desc");
                setOffset(0);
              }}
            >
              <option value="box">Box score</option>
              <option value="advanced">Advanced</option>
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
              <option value="totals">Totals</option>
              <option value="averages">Per recorded game</option>
            </select>
          </label>
          <label>
            From date
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <label>
            Through date
            <input
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          {(dateFrom || dateTo) && (
            <button
              className="button"
              onClick={() => {
                setDateFrom("");
                setDateTo("");
                setOffset(0);
              }}
            >
              Clear dates
            </button>
          )}
        </div>
        {defense && (
          <p className="coverage-note">
            Scoreboard PA includes all opposing points. Fantasy D/ST scoring is
            unavailable.
          </p>
        )}
        {!defense && status?.team_opportunity_coverage && (
          <p className="history-explanation">
            Team opportunities:{" "}
            {status.team_opportunity_coverage.team_game_logs.toLocaleString()}{" "}
            team-game records. Shares divide player totals by matching team
            totals for the selected games. Missing or inconsistent counts leave
            the share unavailable.
          </p>
        )}
        <p className="history-explanation">
          Dates are inclusive. Recent windows use each player’s latest recorded
          games inside the date range, not calendar weeks. Missing games are not
          counted as zero. Open a player for exact dates and percentages.
        </p>
        {error || statusError ? (
          <div className="table-state" role="alert">
            <p>{error || "Couldn’t load refresh status."}</p>
            <button
              className="button"
              onClick={() => setRevision((v) => v + 1)}
            >
              Retry NFL data
            </button>
          </div>
        ) : !page ? (
          <p className="table-state" role="status">
            Loading NFL statistics…
          </p>
        ) : !page.items.length ? (
          <div className="table-state">
            <h3>No statistics in this view yet.</h3>
            <p>
              {status?.last_successful_run
                ? "Try another name, position, or season phase."
                : "Use Force refresh NFL data to import this season."}
            </p>
          </div>
        ) : (
          <>
            <div className="result-meta">
              {page.total.toLocaleString()}{" "}
              {defense ? "team defenses" : "players"} ·{" "}
              {basis === "averages"
                ? "Averages per recorded game"
                : "Totals across recorded logs"}
            </div>
            <div className="table-scroll">
              <table className="research-table">
                <caption className="sr-only">
                  {defense
                    ? "NFL season defense statistics"
                    : "NFL season player statistics"}
                </caption>
                <thead>
                  <tr>
                    <th
                      aria-sort={
                        sort === "name"
                          ? direction === "asc"
                            ? "ascending"
                            : "descending"
                          : "none"
                      }
                    >
                      <button onClick={() => order("name")}>PLAYER</button>
                    </th>
                    <th>TEAM / POS</th>
                    <th>LOGS</th>
                    {visibleColumns.map(([key, label]) => (
                      <th
                        key={key}
                        aria-sort={
                          sort === key
                            ? direction === "asc"
                              ? "ascending"
                              : "descending"
                            : "none"
                        }
                      >
                        <button onClick={() => order(key)}>
                          {label}{" "}
                          {sort === key
                            ? direction === "desc"
                              ? "↓"
                              : "↑"
                            : ""}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((p) => (
                    <tr key={p.gsis_id}>
                      <td>
                        <button
                          className="player-name"
                          onClick={() => setSelected(p.gsis_id)}
                        >
                          <span className="avatar nfl" aria-hidden="true">
                            {p.name
                              .split(" ")
                              .map((n) => n[0])
                              .slice(0, 2)
                              .join("")}
                          </span>
                          {p.name}
                        </button>
                      </td>
                      <td>
                        {p.team} <span className="position">{p.position}</span>
                      </td>
                      <td
                        title={`${p.period_start || ""} to ${p.period_end || ""}`}
                      >
                        {p.logs}
                        {p.short_sample && (
                          <span className="sample-badge">Short sample</span>
                        )}
                      </td>
                      {visibleColumns.map(([key]) => (
                        <td
                          key={key}
                          title={
                            p.advanced_metrics?.[key]
                              ? advancedEvidence(p.advanced_metrics[key])
                              : p.opportunity_shares?.[key]
                                ? `${p.opportunity_shares[key].valid_logs}/${p.opportunity_shares[key].expected_logs} valid paired games; ${value(p.opportunity_shares[key].numerator)} / ${value(p.opportunity_shares[key].denominator)}`
                                : p.coverage?.[key]
                                  ? `${p.coverage[key].observed}/${p.coverage[key].expected} recorded games have this metric`
                                  : "Coverage unavailable"
                          }
                          className={
                            key === "fantasy_points_ppr" ? "ppr-value" : ""
                          }
                        >
                          {p.advanced_metrics?.[key]
                            ? advancedValue(p.advanced_metrics[key])
                            : value(
                                key.endsWith("_share")
                                  ? p.opportunity_shares?.[key]?.value
                                  : basis === "averages"
                                    ? p.averages?.[key]
                                    : p.stats[key],
                              )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination">
              <span>
                {offset + 1}–{Math.min(offset + 20, page.total)} of {page.total}
              </span>
              <div>
                <button
                  className="button"
                  disabled={!offset}
                  onClick={() => setOffset((v) => v - 20)}
                >
                  ← Previous
                </button>
                <button
                  className="button"
                  disabled={offset + 20 >= page.total}
                  onClick={() => setOffset((v) => v + 20)}
                >
                  Next →
                </button>
              </div>
            </div>
          </>
        )}
      </section>
      <p className="fine-print">
        Source: <a href="https://github.com/nflverse/nflverse-data">nflverse</a>{" "}
        (CC BY 4.0) and{" "}
        <a href="https://github.com/nflverse/nfldata">nfldata / Lee Sharpe</a>.
        Normalized and aggregated by RosterIQ. PPR uses source scoring; custom
        league scoring and projections are not applied. A refresh retrieves the
        latest published file, which may lag live games.
      </p>
      {selected && season && (
        <LogDialog
          defense={defense}
          gsis={selected}
          season={season}
          kind={kind}
          revision={revision}
          history={history}
          dateFrom={dateFrom}
          dateTo={dateTo}
          close={() => setSelected(null)}
        />
      )}
    </>
  );
}
