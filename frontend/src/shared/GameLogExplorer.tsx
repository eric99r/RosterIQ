import { DateRange, TeamInput } from "./PlayerFilters";
import { useEffect, useState } from "react";
import {
  advancedEvidence,
  advancedValue,
  getJson,
  type AdvancedMetric,
  type OpportunityShare,
  type Sport,
} from "./api";

interface Summary {
  logs: number;
  stats: Record<string, number | null>;
  averages: Record<string, number | null>;
  opportunity_shares?: Record<string, OpportunityShare>;
  advanced_metrics?: Record<string, AdvancedMetric>;
  advanced_unavailable?: Record<string, string>;
  period_start: string | null;
  period_end: string | null;
  coverage?: Record<string, { missing: number }>;
  rates?: Record<
    string,
    {
      value: number | null;
      numerator: number | null;
      denominator: number | null;
    }
  >;
}
interface Result {
  position?: string;
  unavailable?: Record<string, string>;
  name: string;
  season?: number;
  identity_status?: string;
  total?: number;
  summary?: Summary;
  splits?: {
    venue: Record<string, Summary>;
    opponent: Record<string, Summary>;
  };
  source_status?: {
    source: string;
    freshness: string;
    last_successful_run: {
      id: string;
      ended_at: string | null;
      snapshot_sha256: string | null;
    } | null;
  };
  corrections?: string;
  schedule?: {
    regular_season_bye?: number | null;
    team: string | null;
    team_basis: string;
    total: number;
    coverage: string;
    bye_status: string;
    upcoming?: {
      as_of: string;
      coverage: string;
      scheduled_next_7_days?: number | null;
      scheduled_next_14_days?: number | null;
      next_recorded_fixture?: {
        gameday: string;
        home_team: string;
        away_team: string;
        status: string;
      } | null;
    };
    items: {
      game_id: string;
      gameday: string;
      home_team: string;
      away_team: string;
      status: string;
    }[];
  };
  items: {
    game_id: string;
    gameday: string;
    week?: number;
    team: string;
    opponent: string;
    home?: boolean;
    game_status?: string;
    participation?: string;
    did_not_play?: boolean | null;
    reason?: string | null;
    stats: Record<string, number | null>;
    team_opportunity?: {
      attempts: number | null;
      carries: number | null;
      targets: number | null;
    } | null;
  }[];
}
const nbaColumns = [
  ["fantasy_points", "FPTS"],
  ["minutes", "MIN"],
  ["points", "PTS"],
  ["rebounds", "REB"],
  ["assists", "AST"],
  ["steals", "STL"],
  ["blocks", "BLK"],
  ["turnovers", "TO"],
  ["field_goals_made", "FGM"],
  ["field_goals_attempted", "FGA"],
  ["three_point_field_goals_made", "3PM"],
  ["three_point_field_goals_attempted", "3PA"],
  ["free_throws_made", "FTM"],
  ["free_throws_attempted", "FTA"],
];
const nflColumns = [
  ["fantasy_points_ppr", "PPR"],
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
];
function roleMetrics(position?: string) {
  const receiving = [
    ["targets", "Targets"],
    ["receptions", "Receptions"],
    ["receiving_yards", "Rec yards"],
    ["receiving_tds", "Rec TDs"],
  ];
  switch (position) {
    case "WR":
    case "TE":
      return { stats: receiving, rate: "catch_pct", shares: ["target_share"] };
    case "RB":
    case "FB":
      return {
        stats: [
          ["carries", "Carries"],
          ["rushing_yards", "Rush yards"],
          ["rushing_tds", "Rush TDs"],
          ...receiving.slice(0, 2),
        ],
        rate: "catch_pct",
        shares: ["carry_share", "target_share"],
      };
    case "QB":
      return {
        stats: [
          ["passing_yards", "Pass yards"],
          ["passing_tds", "Pass TDs"],
          ["passing_interceptions", "INT"],
          ["rushing_yards", "Rush yards"],
        ],
        rate: "completion_pct",
        shares: ["pass_attempt_share"],
      };
    case "K":
      return {
        stats: [
          ["fg_made", "FG made"],
          ["fg_att", "FG attempts"],
          ["pat_made", "PAT made"],
        ],
        rate: "field_goal_pct",
        shares: [],
      };
  }
}
const value = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
const statusName = (status?: string) =>
  (status ?? "unknown").replaceAll("_", " ");

function SplitTable({
  splits,
  summary,
  sport,
  defense,
}: {
  splits: NonNullable<Result["splits"]>;
  summary: Summary;
  sport: Sport;
  defense: boolean;
}) {
  const [metric, setMetric] = useState(
    defense ? "sacks" : sport === "NBA" ? "points" : "fantasy_points_ppr",
  );
  const choices = [
    ...Object.keys(summary.stats).map((key) => [key, key.replaceAll("_", " ")]),
    ...Object.keys(summary.rates ?? {}).map((key) => [
      key,
      key.replaceAll("_", " "),
    ]),
    ...Object.entries(summary.advanced_metrics ?? {}).map(([key, row]) => [
      key,
      row.label,
    ]),
    ...Object.keys(summary.opportunity_shares ?? {}).map((key) => [
      key,
      key.replaceAll("_", " "),
    ]),
  ];
  return (
    <details>
      <summary>Home/away and opponent splits</summary>
      <label className="field">
        Split statistic{" "}
        <select value={metric} onChange={(e) => setMetric(e.target.value)}>
          {choices.map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <div className="table-scroll">
        <table className="research-table">
          <caption className="sr-only">Historical performance splits</caption>
          <thead>
            <tr>
              <th>Split</th>
              <th>Games</th>
              <th>Total</th>
              <th>Per game / rate</th>
              <th>Coverage</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(splits).flatMap(([group, buckets]) =>
              Object.entries(buckets).map(([label, row]) => {
                const advanced = row.advanced_metrics?.[metric];
                const share = row.opportunity_shares?.[metric];
                const rate = row.rates?.[metric];
                const observed =
                  advanced?.sample_count ??
                  share?.valid_logs ??
                  (row.coverage?.[metric]
                    ? row.logs - row.coverage[metric].missing
                    : rate?.numerator != null && rate.denominator != null
                      ? row.logs
                      : undefined);
                return (
                  <tr key={`${group}:${label}`}>
                    <td>
                      {group === "opponent" ? "vs " : ""}
                      {label}
                    </td>
                    <td>{row.logs}</td>
                    <td>{value(row.stats[metric])}</td>
                    <td
                      title={advanced ? advancedEvidence(advanced) : undefined}
                    >
                      {advanced
                        ? advancedValue(advanced)
                        : share || rate
                          ? (share?.value ?? rate?.value) == null
                            ? "—"
                            : `${value(share?.value ?? rate?.value)}%`
                          : value(row.averages[metric])}
                    </td>
                    <td>
                      {observed ?? "—"}/{row.logs}
                    </td>
                  </tr>
                );
              }),
            )}
          </tbody>
        </table>
      </div>
      <p className="fine-print">
        Splits use the selected historical games. Unmatched schedule evidence is
        grouped as unknown.
      </p>
    </details>
  );
}

export default function GameLogExplorer({
  sport,
  player,
  season,
  phase,
  history = "season",
  dateFrom = "",
  dateTo = "",
  revision = 0,
  defense = false,
  embedded = false,
}: {
  sport: Sport;
  player: string;
  season?: number;
  phase: string;
  history?: string;
  dateFrom?: string;
  dateTo?: string;
  revision?: number;
  defense?: boolean;
  embedded?: boolean;
}) {
  const [from, setFrom] = useState(dateFrom);
  const [through, setThrough] = useState(dateTo);
  const [opponent, setOpponent] = useState("");
  const [gameStatus, setGameStatus] = useState("");
  const [participation, setParticipation] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const params = new URLSearchParams({
    season_type: phase,
    window: history,
    limit: "10",
    offset: String(offset),
  });
  if (season) params.set("season", String(season));
  if (from) params.set("date_from", from);
  if (through) params.set("date_to", through);
  if (opponent.trim()) params.set("opponent", opponent.trim());
  if (gameStatus) params.set("game_status", gameStatus);
  if (participation) params.set("participation", participation);
  const search = params.toString();
  const invalid = !!(from && through && from > through);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError(false);
    if (invalid) return () => controller.abort();
    const timer = setTimeout(
      () =>
        getJson<Result>(
          `/api/v1/${sport.toLowerCase()}/${defense ? "defenses" : "players"}/${encodeURIComponent(player)}/games?${search}`,
          controller.signal,
        )
          .then(setData)
          .catch(() => {
            if (!controller.signal.aborted) setError(true);
          }),
      200,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [sport, player, search, revision, attempt, invalid, defense]);
  const role =
    sport === "NFL" && !defense ? roleMetrics(data?.position) : undefined;
  const columns = defense
    ? [
        ["sacks", "Sacks"],
        ["interceptions", "INT"],
        ["defensive_tds", "DEF TD"],
        ["special_teams_tds", "ST TD"],
        ["safeties", "Safeties"],
        ["blocked_punts", "Punt BLK"],
        ["blocked_field_goals", "FG BLK"],
        ["blocked_extra_points", "XP BLK"],
        ["opponent_fumble_recoveries_all_units", "Opp FR (all units)"],
        ["scoreboard_points_against", "Scoreboard PA"],
      ]
    : sport === "NBA"
      ? nbaColumns
      : [...nflColumns].sort(
          ([a], [b]) =>
            Number(
              role?.stats.some(([key]) => key === b) ||
                b === "fantasy_points_ppr",
            ) -
            Number(
              role?.stats.some(([key]) => key === a) ||
                a === "fantasy_points_ppr",
            ),
        );
  const total = data?.total ?? data?.items.length ?? 0;
  const run = data?.source_status?.last_successful_run;
  return (
    <section aria-label={`${sport} player game history`}>
      {!embedded && <h2>{data?.name ?? "Player game history"}</h2>}
      <div className="research-filters log-filters">
        <DateRange
          game
          from={from}
          through={through}
          onChange={(a, b) => {
            setFrom(a);
            setThrough(b);
            setOffset(0);
          }}
        />
        <label>
          Opponent abbreviation
          <TeamInput
            value={opponent}
            sport={sport}
            onChange={(value) => {
              setOpponent(value);
              setOffset(0);
            }}
          />
        </label>
        <label>
          Game status
          <select
            value={gameStatus}
            onChange={(e) => {
              setGameStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All statuses</option>
            {(sport === "NBA"
              ? [
                  "final",
                  "scheduled",
                  "in_progress",
                  "postponed",
                  "cancelled",
                  "unknown",
                ]
              : ["result_available", "unknown"]
            ).map((s) => (
              <option key={s} value={s}>
                {statusName(s)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Participation
          <select
            value={participation}
            onChange={(e) => {
              setParticipation(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All participation</option>
            {(sport === "NBA"
              ? ["played", "dnp", "unknown"]
              : ["recorded"]
            ).map((s) => (
              <option key={s} value={s}>
                {s === "dnp" ? "DNP" : statusName(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {invalid && <p role="alert">Start date must not be after end date.</p>}
      {error && (
        <div role="alert">
          Could not load game logs.{" "}
          <button className="button" onClick={() => setAttempt((n) => n + 1)}>
            Retry game logs
          </button>
        </div>
      )}
      {!data && !error && !invalid && <p role="status">Loading game logs…</p>}
      {data && (
        <>
          <p className="fine-print">
            Source:{" "}
            {data.source_status?.source ??
              (sport === "NBA" ? "SportsDataverse / hoopR" : "nflverse")}{" "}
            · {data.source_status?.freshness ?? "Freshness unknown"} · Last
            successful refresh:{" "}
            {run?.ended_at
              ? new Date(run.ended_at).toLocaleString()
              : "Unknown"}
            {run?.snapshot_sha256
              ? ` · Snapshot ${run.snapshot_sha256.slice(0, 12)}`
              : ""}
          </p>
          {data.identity_status === "unresolved" && (
            <p className="coverage-note">
              Source player verified by GSIS ID. Link to the catalog is awaiting
              identity review.
            </p>
          )}
          {data.summary && (
            <section aria-label="Historical summary">
              <p>
                <strong>
                  {data.summary.logs}{" "}
                  {sport === "NBA" ? "played records" : "recorded games"}
                </strong>{" "}
                · {data.summary.period_start ?? "No observations"} through{" "}
                {data.summary.period_end ?? "—"}.{" "}
                {sport === "NFL" && !defense
                  ? "Averages use recorded games only. Missing weeks have no player stat line and are excluded."
                  : "Summary covers all matching games before pagination."}
              </p>
              <div className="history-cards">
                {(defense
                  ? [
                      ["sacks", "Sacks"],
                      ["interceptions", "Interceptions"],
                      ["defensive_tds", "Defensive TDs"],
                      ["special_teams_tds", "Special teams TDs"],
                    ]
                  : sport === "NBA"
                    ? [
                        ["fantasy_points", "Fantasy points"],
                        ["points", "Points"],
                        ["rebounds", "Rebounds"],
                        ["assists", "Assists"],
                      ]
                    : [["fantasy_points_ppr", "PPR"], ...(role?.stats ?? [])]
                ).map(([key, label]) => (
                  <div key={key}>
                    <span>{label} total</span>
                    <strong>{value(data.summary?.stats[key])}</strong>
                    <small>
                      {value(data.summary?.averages?.[key])} per{" "}
                      {sport === "NBA" ? "played" : "recorded"} game
                    </small>
                  </div>
                ))}
                {Object.entries(data.summary.rates ?? {})
                  .filter(([key]) => !role || role.rate === key)
                  .map(([key, rate]) => (
                    <div key={key}>
                      <span>{key.replaceAll("_", " ")}</span>
                      <strong>
                        {value(rate.value)}
                        {rate.value == null ? "" : "%"}
                      </strong>
                      <small>
                        {value(rate.numerator)} / {value(rate.denominator)}
                      </small>
                    </div>
                  ))}
                {Object.entries(data.summary.opportunity_shares ?? {})
                  .filter(([key]) => !role || role.shares.includes(key))
                  .map(([key, share]) => (
                    <div key={key}>
                      <span>{key.replaceAll("_", " ")}</span>
                      <strong>
                        {value(share.value)}
                        {share.value == null ? "" : "%"}
                      </strong>
                      <small>
                        {share.complete
                          ? `${value(share.numerator)} / ${value(share.denominator)}`
                          : `${share.valid_logs}/${share.expected_logs} valid paired games`}
                      </small>
                    </div>
                  ))}
              </div>
              {Object.keys(data.summary.advanced_metrics ?? {}).length > 0 && (
                <details>
                  <summary>Advanced metrics &amp; definitions</summary>
                  <div className="table-scroll">
                    <table className="research-table">
                      <thead>
                        <tr>
                          <th>Metric</th>
                          <th>Value</th>
                          <th>Numerator / denominator</th>
                          <th>Sample</th>
                          <th>Definition</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(
                          data.summary.advanced_metrics ?? {},
                        ).map(([key, metric]) => (
                          <tr key={key}>
                            <td>{metric.label}</td>
                            <td>{advancedValue(metric)}</td>
                            <td>
                              {value(metric.numerator)} /{" "}
                              {value(metric.denominator)}
                            </td>
                            <td title={advancedEvidence(metric)}>
                              {metric.sample_count}/{metric.expected_count}
                            </td>
                            <td>
                              {metric.definition}
                              {metric.reason
                                ? ` · ${metric.reason.replaceAll("_", " ")}`
                                : ""}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {Object.entries(data.summary.advanced_unavailable ?? {}).map(
                    ([key, reason]) => (
                      <p className="fine-print" key={key}>
                        {key.replaceAll("_", " ")}: {reason}.
                      </p>
                    ),
                  )}
                </details>
              )}
              {data.splits && (
                <SplitTable
                  splits={data.splits}
                  summary={data.summary}
                  sport={sport}
                  defense={defense}
                />
              )}
              {Object.values(data.summary.coverage ?? {}).some(
                (c) => c.missing > 0,
              ) && (
                <p className="coverage-note">
                  Some selected statistics are missing. Their totals and
                  averages remain unavailable.
                </p>
              )}
            </section>
          )}
          {!data.items.length ? (
            <p className="table-state">
              No recorded game logs match these filters.
            </p>
          ) : (
            <div className="table-scroll">
              <table className="research-table game-lines">
                <caption className="sr-only">Game logs for {data.name}</caption>
                <thead>
                  <tr>
                    {sport === "NFL" && <th>WK</th>}
                    <th>Date</th>
                    <th>Matchup</th>
                    <th>Game status</th>
                    <th>Participation</th>
                    {columns.map(([key, label]) => (
                      <th className="numeric" key={key}>
                        {label}
                      </th>
                    ))}
                    {sport === "NFL" && !defense && (
                      <>
                        <th>Team Pass ATT</th>
                        <th>Team CAR</th>
                        <th>Team TGT</th>
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((log) => (
                    <tr key={log.game_id}>
                      {sport === "NFL" && <td>{log.week}</td>}
                      <td>{log.gameday}</td>
                      <td>
                        {log.team}{" "}
                        {sport === "NFL" && log.home === false ? "@" : "vs"}{" "}
                        {log.opponent}
                      </td>
                      <td>{statusName(log.game_status)}</td>
                      <td>
                        {log.participation === "dnp" ||
                        log.did_not_play === true
                          ? `DNP${log.reason ? `: ${log.reason}` : ""}`
                          : (log.participation ??
                            (sport === "NFL"
                              ? "recorded"
                              : log.did_not_play === false
                                ? "played"
                                : "unknown"))}
                      </td>
                      {columns.map(([key]) => (
                        <td className="numeric" key={key}>
                          {value(log.stats[key])}
                        </td>
                      ))}
                      {sport === "NFL" && !defense && (
                        <>
                          <td>{value(log.team_opportunity?.attempts)}</td>
                          <td>{value(log.team_opportunity?.carries)}</td>
                          <td>{value(log.team_opportunity?.targets)}</td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {total > 0 && (
            <div className="pagination">
              <button
                className="button"
                disabled={!offset}
                onClick={() => setOffset((n) => Math.max(0, n - 10))}
              >
                Previous games
              </button>
              <span>
                {Math.min(offset + 1, total)}–{Math.min(offset + 10, total)} of{" "}
                {total}
              </span>
              <button
                className="button"
                disabled={offset + 10 >= total}
                onClick={() => setOffset((n) => n + 10)}
              >
                Next games
              </button>
            </div>
          )}
          <section aria-label="Team schedule context">
            <h3>Upcoming team schedule</h3>
            {data.schedule?.upcoming &&
              (sport === "NBA" ? (
                <p>
                  Next 7 days:{" "}
                  {value(data.schedule.upcoming.scheduled_next_7_days)}{" "}
                  scheduled games · Next 14 days:{" "}
                  {value(data.schedule.upcoming.scheduled_next_14_days)}{" "}
                  scheduled games · as of {data.schedule.upcoming.as_of}
                </p>
              ) : (
                <p>
                  Next recorded fixture:{" "}
                  {data.schedule.upcoming.next_recorded_fixture
                    ? `${data.schedule.upcoming.next_recorded_fixture.gameday} · ${data.schedule.upcoming.next_recorded_fixture.away_team} @ ${data.schedule.upcoming.next_recorded_fixture.home_team} · ${statusName(data.schedule.upcoming.next_recorded_fixture.status)}`
                    : "Unavailable"}{" "}
                  · as of {data.schedule.upcoming.as_of}
                </p>
              ))}
            <p>
              {defense
                ? `${data.schedule?.team ?? player}: whole team defense/special teams unit.`
                : data.schedule?.team
                  ? `${data.schedule.team}: last observed team in this season, not a verified current roster.`
                  : "No observed team or schedule is available."}
            </p>
            {!!data.schedule?.items.length && (
              <div className="table-scroll">
                <table className="research-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Matchup</th>
                      <th>Game status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.schedule.items.map((game) => (
                      <tr key={game.game_id}>
                        <td>{game.gameday}</td>
                        <td>
                          {game.away_team} @ {game.home_team}
                        </td>
                        <td>{statusName(game.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p>
                  Showing {data.schedule.items.length} of {data.schedule.total}{" "}
                  upcoming recorded team fixtures.
                </p>
              </div>
            )}
            {!data.schedule?.items.length && (
              <p>
                No upcoming fixtures recorded. Schedule coverage may be
                unavailable or this season may be over.
              </p>
            )}
          </section>
          <p className="coverage-note">
            {sport === "NFL" &&
              (data.schedule?.regular_season_bye
                ? `${defense ? "Regular-season" : "Last observed team"} bye: week ${data.schedule.regular_season_bye} (derived from 17 scheduled games). `
                : "Team bye unverified. ")}
            {!defense &&
              "Missing player rows do not prove a zero, DNP or bye. "}
            {sport === "NFL"
              ? "NFL scores mean result available; final/live status and participation are not supplied."
              : "NBA game status comes from the separate schedule feed; an unmatched game is unknown. DNPs are explicit source flags."}{" "}
            — means unavailable.
          </p>
          <p className="fine-print">
            {data.corrections ??
              "Current corrected source snapshot; per-stat revision history is unavailable."}
          </p>
          {data.unavailable && (
            <div className="coverage-note">
              <strong>Coverage limits</strong>
              <ul>
                {Object.entries(data.unavailable).map(([key, reason]) => (
                  <li key={key}>
                    {key.replaceAll("_", " ")}: {reason}
                  </li>
                ))}
              </ul>
              <p>
                Scoreboard PA includes all opposing points; it is not fantasy
                points allowed. Opp FR is the team's opponent-fumble recoveries
                across all units, not a verified D/ST scoring input.
              </p>
            </div>
          )}
        </>
      )}
    </section>
  );
}
