import { LeagueBadge, LeagueControls } from "./league/LeagueContext";
import { useLeagueResearch } from "./league/useLeagueResearch";
import { PositionOptions } from "../../shared/PlayerFilters";
import { Icon, MobileFilters } from "../../shared/SportsUI";
import { useEffect, useRef, useState } from "react";
import { getJson, type OpportunityShare, type Sport } from "../../shared/api";

type Label = "rising" | "falling" | "steady" | "insufficient_evidence";
type Dimension = "role" | "production";
interface Sample {
  average: number | null;
  observed: number;
  expected: number;
  missing: number;
}
interface Change {
  label: Label;
  fields: string[];
  recent: Sample | null;
  baseline: Sample | null;
  absolute_delta: number | null;
  relative_delta_pct: number | null;
  reasons: string[];
  threshold: { effective_absolute: number } | null;
}
interface Window {
  games: number;
  requested_games: number;
  minimum_games: number;
  start: string | null;
  end: string | null;
  game_ids: string[];
}
interface Trend {
  provider_player_id: string;
  name: string;
  team: string;
  position: string;
  role: Change;
  production: Change;
  recent_window: Window;
  baseline_window: Window;
  rule_version: string;
  denominator: string;
  opportunity_share?: {
    metrics: Record<
      string,
      {
        recent: OpportunityShare;
        baseline: OpportunityShare;
        percentage_point_delta: number | null;
        reason: string | null;
      }
    >;
  };
}
interface Page {
  items: Trend[];
  total: number;
  season: number;
  as_of: string;
  source_status: {
    source: string;
    freshness: string;
    age_seconds: number | null;
    last_successful_run: {
      ended_at: string | null;
      fetched_at: string | null;
    } | null;
    latest_run: { effective_status: string } | null;
  };
}
interface Log {
  game_id: string;
  gameday: string;
  team: string;
  opponent: string;
  stats: Record<string, number | null>;
}
const labels: Record<Label, string> = {
  rising: "Rising",
  falling: "Falling",
  steady: "Steady",
  insufficient_evidence: "Insufficient evidence",
};
const metrics: Record<string, string> = {
  minutes: "Minutes",
  points: "Points",
  fantasy_points_ppr: "PPR points",
  attempts: "Pass attempts",
  carries: "Carries",
  targets: "Targets",
  sacks: "Sacks",
  interceptions: "Interceptions",
};
const reasons: Record<string, string> = {
  short_recent_sample: "Too few recent games",
  short_baseline_sample: "Too few baseline games",
  missing_recent_metric: "Recent values are missing",
  missing_baseline_metric: "Baseline values are missing",
  unsupported_position_opportunity_metric:
    "No supported opportunity metric for this position",
  position_changed_between_observations: "Position changed across these games",
};
const value = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
const signed = (n: number | null) =>
  n == null ? "—" : `${n > 0 ? "+" : ""}${value(n)}`;
function relevantShares(trend: Trend) {
  const keys =
    trend.position === "QB"
      ? ["pass_attempt_share", "carry_share"]
      : ["RB", "FB"].includes(trend.position)
        ? ["carry_share", "target_share"]
        : ["WR", "TE"].includes(trend.position)
          ? ["target_share"]
          : [];
  return Object.entries(trend.opportunity_share?.metrics ?? {}).filter(
    ([key]) => keys.includes(key),
  );
}
const timestamp = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString() : "Unknown";
const reason = (change: Change) =>
  change.reasons.length
    ? change.reasons
        .map((r) => reasons[r] ?? "Evidence unavailable")
        .join(" · ")
    : `Change ${signed(change.absolute_delta)}; classification threshold ±${value(change.threshold?.effective_absolute)} per game.`;

function dimensionName(d: Dimension, defense: boolean) {
  if (defense) return d === "role" ? "Sacks" : "Interceptions";
  return d === "role" ? "Opportunity" : "Production";
}

function Evidence({
  trend,
  sport,
  season,
  phase,
  asOf,
  close,
}: {
  trend: Trend;
  sport: Sport;
  season: number;
  phase: string;
  asOf: string;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [logs, setLogs] = useState<Log[] | null>(null);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    dialog.current?.showModal();
    return () => previous?.focus();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setLogs(null);
    setError(false);
    const params = new URLSearchParams({
      season: String(season),
      season_type: phase,
      date_to: asOf,
      window: "season",
    });
    params.set("limit", "100");
    for (const id of [
      ...trend.recent_window.game_ids,
      ...trend.baseline_window.game_ids,
    ])
      params.append("game_id", id);
    getJson<{ items: Log[] }>(
      `/api/v1/${sport.toLowerCase()}/${trend.position === "D/ST" ? "defenses" : "players"}/${encodeURIComponent(trend.provider_player_id)}/games?${params}`,
      controller.signal,
    )
      .then((data) => setLogs(data.items))
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [trend, sport, season, phase, asOf, retry]);
  const fields = [
    ...new Set([...trend.role.fields, ...trend.production.fields]),
  ];
  return (
    <dialog
      ref={dialog}
      className="game-dialog trend-dialog"
      aria-label="Trend evidence"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="dialog-content">
        <div className="section-heading">
          <p className="eyebrow">THE GAMES BEHIND THE CHANGE</p>
          <button
            className="icon-button"
            aria-label="Close trend evidence"
            onClick={close}
          >
            ×
          </button>
        </div>
        <h2>{trend.name}</h2>
        <p>
          {trend.team} · {trend.position} · {trend.denominator}
        </p>
        {relevantShares(trend).length > 0 && (
          <section aria-label="Opportunity share changes">
            <h3>Team opportunity shares</h3>
            <div className="table-scroll">
              <table className="research-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Baseline</th>
                    <th>Recent</th>
                    <th>Change (pp)</th>
                  </tr>
                </thead>
                <tbody>
                  {relevantShares(trend).map(([key, change]) => (
                    <tr key={key}>
                      <td>{key.replaceAll("_", " ")}</td>
                      <td>
                        {value(change.baseline.value)}
                        {change.baseline.value == null ? "" : "%"}
                        <br />
                        <small>
                          {value(change.baseline.numerator)} /{" "}
                          {value(change.baseline.denominator)} ·{" "}
                          {change.baseline.valid_logs}/
                          {change.baseline.expected_logs} games
                        </small>
                      </td>
                      <td>
                        {value(change.recent.value)}
                        {change.recent.value == null ? "" : "%"}
                        <br />
                        <small>
                          {value(change.recent.numerator)} /{" "}
                          {value(change.recent.denominator)} ·{" "}
                          {change.recent.valid_logs}/
                          {change.recent.expected_logs} games
                        </small>
                      </td>
                      <td title={change.reason?.replaceAll("_", " ")}>
                        {signed(change.percentage_point_delta)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
        <div className="trend-comparisons">
          {(["role", "production"] as const).map((d) => (
            <section key={d}>
              <h3>
                {dimensionName(d, trend.position === "D/ST")}:{" "}
                {labels[trend[d].label]}
              </h3>
              <p>
                {trend[d].fields.map((f) => metrics[f] ?? f).join(" + ") ||
                  "Unavailable"}
              </p>
              <p>
                Baseline {value(trend[d].baseline?.average)} → Recent{" "}
                {value(trend[d].recent?.average)}
              </p>
              <p>{reason(trend[d])}</p>
              <p>
                Relative change:{" "}
                {trend[d].relative_delta_pct == null
                  ? "Unavailable (missing values or nonpositive baseline)"
                  : `${signed(trend[d].relative_delta_pct)}%`}
              </p>
            </section>
          ))}
        </div>
        {error && (
          <div role="alert">
            Could not load the supporting game logs.{" "}
            <button className="button" onClick={() => setRetry((n) => n + 1)}>
              Retry game logs
            </button>
          </div>
        )}
        {!logs && !error && <p role="status">Loading supporting games…</p>}
        {(["recent_window", "baseline_window"] as const).map((key) => {
          const window = trend[key];
          const rows = window.game_ids.map((id) => ({
            id,
            log: logs?.find((log) => log.game_id === id),
          }));
          return (
            <section
              key={key}
              aria-label={
                key === "recent_window" ? "Recent games" : "Baseline games"
              }
            >
              <h3>
                {key === "recent_window" ? "Recent" : "Baseline"} ·{" "}
                {window.games}/{window.requested_games} games
              </h3>
              <p>
                {window.start ?? "No start date"} through{" "}
                {window.end ?? "No end date"} · Minimum {window.minimum_games}
              </p>
              {logs && (
                <div className="table-scroll">
                  <table className="research-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Matchup</th>
                        {fields.map((f) => (
                          <th key={f}>{metrics[f] ?? f}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map(({ id, log }) => (
                        <tr key={id}>
                          <td>{log?.gameday ?? "Unavailable"}</td>
                          <td>
                            {log
                              ? `${log.team} vs ${log.opponent}`
                              : "Game no longer in current source"}
                          </td>
                          {fields.map((f) => (
                            <td key={f}>{value(log?.stats[f])}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!rows.length && <p>No games in this window.</p>}
                </div>
              )}
            </section>
          );
        })}
        <p className="coverage-note">
          — means unavailable, not zero. The two windows do not overlap. Logs
          use the current corrected source; reload trends after refreshing
          source data. Rule: {trend.rule_version}.
        </p>
      </div>
    </dialog>
  );
}

function SportTrends({ sport }: { sport: Sport }) {
  const [season, setSeason] = useState("");
  const [seasons, setSeasons] = useState<number[]>([]);
  const [statusError, setStatusError] = useState(false);
  const [phase, setPhase] = useState("REG");
  const [position, setPosition] = useState("");
  const defense = sport === "NFL" && position === "D/ST";
  const [query, setQuery] = useState("");
  const [windows, setWindows] = useState(sport === "NBA" ? "5,10" : "3,3");
  const [dimension, setDimension] = useState<Dimension>("role");
  const [label, setLabel] = useState<Label | "">("");
  const [sort, setSort] = useState("name");
  const [direction, setDirection] = useState("asc");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<Trend | null>(null);
  const [recent, baseline] = windows.split(",");
  const params = new URLSearchParams({
    sport,
    season_type: phase,
    recent_games: recent,
    baseline_games: baseline,
    q: query,
    position,
    sort,
    direction,
    limit: "12",
    offset: String(offset),
  });
  if (season) params.set("season", season);
  if (label) params.set(`${dimension}_label`, label);
  const search = params.toString();
  const reset = () => {
    setOffset(0);
    setSelected(null);
  };
  useEffect(() => {
    const controller = new AbortController();
    setStatusError(false);
    getJson<{ supported_seasons: number[] }>(
      `/api/v1/${sport.toLowerCase()}/status`,
      controller.signal,
    )
      .then((data) => setSeasons(data.supported_seasons))
      .catch(() => {
        if (!controller.signal.aborted) setStatusError(true);
      });
    return () => controller.abort();
  }, [sport, revision]);
  useEffect(() => {
    const controller = new AbortController();
    setPage(null);
    setError(false);
    setSelected(null);
    const timer = setTimeout(() => {
      getJson<Page>(`/api/v1/trends?${search}`, controller.signal)
        .then(setPage)
        .catch(() => {
          if (!controller.signal.aborted) setError(true);
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [search, revision]);
  const league = useLeagueResearch(
    sport,
    season ? Number(season) : page?.season,
  );
  const visibleRows =
    page?.items.filter((trend) =>
      league.matches(
        league.statistical(
          trend.provider_player_id,
          trend.position === "D/ST" ? "TEAM_DEFENSE" : "ATHLETE",
        ),
      ),
    ) ?? [];
  return (
    <>
      <LeagueControls
        league={league}
        count={page?.items.length ?? 0}
        visible={visibleRows.length}
      />
      <div className="research-filters trend-filters">
        <label>
          Season
          <select
            value={season}
            onChange={(e) => {
              setSeason(e.target.value);
              reset();
            }}
          >
            <option value="">Current season</option>
            {seasons.map((s) => (
              <option key={s} value={s}>
                {sport === "NBA" ? `${s}–${String(s + 1).slice(-2)}` : s}
              </option>
            ))}
          </select>
        </label>
        <label>
          Phase
          <select
            value={phase}
            onChange={(e) => {
              setPhase(e.target.value);
              reset();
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
            onChange={(e) => {
              setPosition(e.target.value);
              reset();
            }}
          >
            <option value="">
              {sport === "NFL" ? "All fantasy positions" : "All positions"}
            </option>
            <PositionOptions sport={sport} />
          </select>
        </label>
        <label>
          Compare windows
          <select
            value={windows}
            onChange={(e) => {
              setWindows(e.target.value);
              reset();
            }}
          >
            <option value="3,3">Last 3 vs preceding 3</option>
            <option value="3,5">Last 3 vs preceding 5</option>
            <option value="5,10">Last 5 vs preceding 10</option>
          </select>
        </label>
        <label className="research-search">
          Search trends
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              reset();
            }}
            placeholder={
              defense ? "Team defense name or abbreviation" : "Player name"
            }
          />
        </label>
        <MobileFilters
          active={
            dimension !== "role" || sort !== "name" || direction !== "asc"
          }
        >
          <label>
            Trend dimension
            <select
              value={dimension}
              onChange={(e) => {
                setDimension(e.target.value as Dimension);
                reset();
              }}
            >
              <option value="role">{dimensionName("role", defense)}</option>
              <option value="production">
                {dimensionName("production", defense)}
              </option>
            </select>
          </label>
          <label>
            Sort by
            <select
              value={sort}
              onChange={(e) => {
                setSort(e.target.value);
                reset();
              }}
            >
              <option value="name">Player name</option>
              <option value="role_delta">
                {dimensionName("role", defense)} change
              </option>
              <option value="production_delta">
                {dimensionName("production", defense)} change
              </option>
            </select>
          </label>
          <label>
            Order
            <select
              value={direction}
              onChange={(e) => {
                setDirection(e.target.value);
                reset();
              }}
            >
              <option value="asc">Ascending</option>
              <option value="desc">Descending</option>
            </select>
          </label>
        </MobileFilters>
      </div>
      <div className="trend-tabs" aria-label="Trend direction">
        {(
          ["", "rising", "falling", "steady", "insufficient_evidence"] as const
        ).map((l) => (
          <button
            key={l}
            className="button"
            aria-pressed={label === l}
            onClick={() => {
              setLabel(l);
              reset();
            }}
          >
            {l ? labels[l] : "All trends"}
          </button>
        ))}
      </div>
      <details className="explanation">
        <summary>How trends are calculated</summary>
        <p className="coverage-note">
          {defense
            ? "D/ST trends measure sacks and interceptions per recorded team game. Rising means more events per game. Fantasy D/ST scoring is unavailable."
            : sport === "NBA"
              ? "Opportunity measures minutes; production measures points. DNP and unknown participation are excluded."
              : "Opportunity measures pass attempts, carries + targets, or targets by position; production measures source PPR. Select D/ST for team-defense trends. Filter a position to compare like units."}{" "}
          Full window samples are required. These are observed changes, not
          predictions or injury explanations.
        </p>
      </details>
      {statusError && (
        <p role="alert">
          Season choices are unavailable. Current-season research can still
          load.{" "}
          <button className="button" onClick={() => setRevision((n) => n + 1)}>
            Retry season choices
          </button>
        </p>
      )}
      {error && (
        <div role="alert" className="table-state">
          Could not load trend evidence.{" "}
          <button className="button" onClick={() => setRevision((n) => n + 1)}>
            Retry trends
          </button>
        </div>
      )}
      {!page && !error && (
        <p role="status" className="table-state">
          Loading trend evidence…
        </p>
      )}
      {page && (
        <>
          <section className="freshness-bar" aria-label="Trend data freshness">
            <div>
              <strong>
                {page.source_status.source === "sportsdataverse"
                  ? "SportsDataverse / hoopR (ESPN)"
                  : "nflverse"}{" "}
                · {page.source_status.freshness}
              </strong>
              <p>
                Source age:{" "}
                {page.source_status.age_seconds == null
                  ? "Unknown"
                  : `${value(page.source_status.age_seconds / 3600)} hours`}{" "}
                · Last successful refresh:{" "}
                {timestamp(page.source_status.last_successful_run?.ended_at)}
              </p>
              <p>
                Latest import attempt:{" "}
                {page.source_status.latest_run?.effective_status ?? "None"} ·
                Comparison cutoff {page.as_of} · Season {page.season}
                {sport === "NBA" ? `–${String(page.season + 1).slice(-2)}` : ""}
              </p>
            </div>
          </section>
          <p>
            {page.total} players match ·{" "}
            {dimension === "role" ? "Opportunity" : "Production"}{" "}
            {label ? labels[label].toLowerCase() : "across all directions"}
          </p>
          {!page.total && (
            <div className="table-state">
              <h2>No matching trend evidence.</h2>
              <p>
                Try another filter or import this season from the {sport}{" "}
                research page.
              </p>
              <a href={sport === "NBA" ? "#nba" : "#nfl"}>
                Open {sport} research
              </a>
            </div>
          )}
          <div className="trend-grid">
            {visibleRows.map((trend) => (
              <article key={trend.provider_player_id} className="trend-card">
                <div className="trend-card-heading">
                  <div>
                    <h2>{trend.name}</h2>
                    <LeagueBadge
                      badge={league.statistical(
                        trend.provider_player_id,
                        trend.position === "D/ST" ? "TEAM_DEFENSE" : "ATHLETE",
                      )}
                    />
                    <p>
                      {trend.team} · {trend.position}
                    </p>
                  </div>
                  <span className={`trend-badge ${trend[dimension].label}`}>
                    {labels[trend[dimension].label]}
                  </span>
                </div>
                {(["role", "production"] as const).map((d) => (
                  <section key={d} className="trend-change">
                    <div>
                      <h3>{dimensionName(d, trend.position === "D/ST")}</h3>
                      <span className={`trend-badge ${trend[d].label}`}>
                        {labels[trend[d].label]}
                      </span>
                    </div>
                    <p>
                      {trend[d].fields
                        .map((f) => metrics[f] ?? f)
                        .join(" + ") || "Metric unavailable"}{" "}
                      per game
                    </p>
                    <div className="trend-values">
                      <span>
                        Baseline
                        <strong>{value(trend[d].baseline?.average)}</strong>
                      </span>
                      <span>
                        Recent<strong>{value(trend[d].recent?.average)}</strong>
                      </span>
                      <span>
                        Change<strong>{signed(trend[d].absolute_delta)}</strong>
                      </span>
                    </div>
                    <p className="trend-reason">{reason(trend[d])}</p>
                  </section>
                ))}
                <p className="coverage-note">
                  Recent {trend.recent_window.games}/
                  {trend.recent_window.requested_games} games · Baseline{" "}
                  {trend.baseline_window.games}/
                  {trend.baseline_window.requested_games} games
                </p>
                {relevantShares(trend).map(([key, change]) => (
                  <p key={key} className="trend-reason">
                    {key.replaceAll("_", " ")}:{" "}
                    {change.percentage_point_delta == null
                      ? "unavailable"
                      : `${signed(change.percentage_point_delta)} pp`}
                  </p>
                ))}
                <button
                  className="button"
                  onClick={() => setSelected(trend)}
                  aria-label={`Inspect ${trend.name}`}
                >
                  Inspect evidence & games ↗
                </button>
              </article>
            ))}
          </div>
          {page.total > 0 && (
            <div className="pagination">
              <button
                className="button"
                disabled={!offset}
                onClick={() => {
                  setOffset((n) => Math.max(0, n - 12));
                  setSelected(null);
                }}
              >
                Previous
              </button>
              <span>
                {offset + 1}–{Math.min(offset + 12, page.total)} of {page.total}
              </span>
              <button
                className="button"
                disabled={offset + 12 >= page.total}
                onClick={() => {
                  setOffset((n) => n + 12);
                  setSelected(null);
                }}
              >
                Next
              </button>
            </div>
          )}
          {selected && (
            <Evidence
              trend={selected}
              sport={sport}
              season={page.season}
              phase={phase}
              asOf={page.as_of}
              close={() => setSelected(null)}
            />
          )}
        </>
      )}
      <p className="coverage-note">
        Missing values display —; zero remains 0. Team-share changes, routes,
        and injury explanations are unavailable. Historical dates use the
        current corrected source, not a record of what was known at that time.
      </p>
      <p className="coverage-note">
        Data:{" "}
        {sport === "NBA" ? (
          <a href="https://github.com/sportsdataverse/hoopR-nba-data">
            SportsDataverse / hoopR, upstream ESPN
          </a>
        ) : (
          <a href="https://github.com/nflverse/nflverse-data">nflverse</a>
        )}{" "}
        · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
        RosterIQ filters observations and calculates comparison windows and
        trends.
      </p>
    </>
  );
}

export default function Trends({
  initialSport = "NBA",
}: {
  initialSport?: Sport;
}) {
  const [sport, setSport] = useState<Sport>(initialSport);
  return (
    <section aria-label="Player trends">
      <div className="page-heading">
        <div>
          <h1>Player trends</h1>
          <p className="intro">
            Rising or falling, with the games to explain it.
          </p>
        </div>
      </div>
      <div className="trend-tabs" aria-label="Trend sport">
        {(["NBA", "NFL"] as const).map((s) => (
          <button
            className="button"
            key={s}
            aria-pressed={sport === s}
            onClick={() => setSport(s)}
          >
            <Icon name={s === "NBA" ? "nba" : "nfl"} />
            {s}
          </button>
        ))}
      </div>
      <SportTrends key={sport} sport={sport} />
    </section>
  );
}
