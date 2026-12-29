import { DateRange } from "../../shared/PlayerFilters";
import { useEffect, useRef, useState } from "react";
import { SelectedMovePreview } from "../teams/AddDropComparison";
import { LeagueBadge, LeagueControls } from "./league/LeagueContext";
import { useLeagueResearch } from "./league/useLeagueResearch";
import {
  advancedEvidence,
  advancedValue,
  getJson,
  type AdvancedMetric,
  type OpportunityShare,
  type Sport,
} from "../../shared/api";

type AssetType = "ATHLETE" | "TEAM_DEFENSE";
interface Candidate {
  id: string;
  name: string;
  team: string | null;
  position: string | null;
  resolution: string;
}
interface Summary {
  logs: number;
  stats: Record<string, number | null>;
  averages: Record<string, number | null>;
  advanced_metrics?: Record<string, AdvancedMetric>;
  opportunity_shares?: Record<string, OpportunityShare>;
  coverage: Record<string, { observed: number; expected: number }>;
  rates: Record<
    string,
    {
      value: number | null;
      numerator: number | null;
      denominator: number | null;
    }
  >;
  period_start: string | null;
  period_end: string | null;
}
interface Entry {
  selection: string;
  resolved_selection: string;
  name: string;
  identity_status: string;
  reason: string | null;
  summary: Summary;
  source_status: {
    source: string;
    freshness: string;
    last_successful_run: { ended_at: string } | null;
  } | null;
}
interface Result {
  items: Entry[];
  metrics: string[];
  denominator: string;
}

const number = (value: number | null | undefined) =>
  value == null
    ? "—"
    : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
const metricLabel = (key: string) =>
  ({
    fantasy_points_ppr: "Source PPR points",
    scoreboard_points_against: "Scoreboard points against",
    opponent_fumble_recoveries_all_units:
      "Opponent fumble recoveries (all units)",
    fantasy_points_allowed: "Fantasy points allowed",
  })[key] ?? key.replaceAll("_", " ");

function initialParams() {
  return new URLSearchParams(window.location.hash.split("?")[1] ?? "");
}

export default function Comparison() {
  const [initial] = useState(initialParams);
  const focusResults = useRef(initial.get("focus") === "results");
  const [sport, setSport] = useState<Sport>(
    initial.get("sport") === "NBA" ? "NBA" : "NFL",
  );
  const [assetType, setAssetType] = useState<AssetType>(
    initial.get("sport") !== "NBA" &&
      initial.get("asset_type") === "TEAM_DEFENSE"
      ? "TEAM_DEFENSE"
      : "ATHLETE",
  );
  const [season, setSeason] = useState(initial.get("season") ?? "");
  const [seasons, setSeasons] = useState<number[]>([]);
  const [phase, setPhase] = useState(
    initial.get("season_type") === "POST" ? "POST" : "REG",
  );
  const [from, setFrom] = useState(initial.get("date_from") ?? "");
  const [through, setThrough] = useState(initial.get("date_to") ?? "");
  const [ids, setIds] = useState(
    [...new Set(initial.getAll("selection"))].slice(0, 4),
  );
  const [names, setNames] = useState<Record<string, string>>({});
  const [query, setQuery] = useState("");
  const [searchOffset, setSearchOffset] = useState(0);
  const [candidates, setCandidates] = useState<{
    items: Candidate[];
    total: number;
  } | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [searchError, setSearchError] = useState(false);
  const [error, setError] = useState(false);
  const [statusError, setStatusError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [copyMessage, setCopyMessage] = useState("");
  const selection = new URLSearchParams({
    sport,
    asset_type: assetType,
    season_type: phase,
  });
  if (season) selection.set("season", season);
  if (from) selection.set("date_from", from);
  if (through) selection.set("date_to", through);
  ids.forEach((id) => selection.append("selection", id));
  const search = selection.toString();
  const invalid = Boolean(from && through && from > through);

  useEffect(() => {
    const controller = new AbortController();
    setStatusError(false);
    getJson<{ season: number; supported_seasons: number[] }>(
      `/api/v1/${sport.toLowerCase()}/status`,
      controller.signal,
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setSeasons(data.supported_seasons);
        setSeason((value) =>
          data.supported_seasons.includes(Number(value))
            ? value
            : String(data.season),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatusError(true);
      });
    return () => controller.abort();
  }, [sport, retry]);

  useEffect(() => {
    const controller = new AbortController();
    setCandidates(null);
    setSearchError(false);
    const timer = setTimeout(() => {
      const params = new URLSearchParams({
        sport,
        asset_type: assetType,
        q: query.trim(),
        limit: "8",
        offset: String(searchOffset),
      });
      getJson<{ items: Candidate[]; total: number }>(
        `/api/v1/discovery/players?${params}`,
        controller.signal,
      )
        .then((data) => {
          if (!controller.signal.aborted) setCandidates(data);
        })
        .catch(() => {
          if (!controller.signal.aborted) setSearchError(true);
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [sport, assetType, query, searchOffset, retry]);

  useEffect(() => {
    const controller = new AbortController();
    setResult(null);
    setError(false);
    setCopyMessage("");
    window.history.replaceState(null, "", `#compare?${search}`);
    if (ids.length && season && !invalid) {
      getJson<Result>(`/api/v1/comparison?${search}`, controller.signal)
        .then((data) => {
          if (!controller.signal.aborted) setResult(data);
        })
        .catch(() => {
          if (!controller.signal.aborted) setError(true);
        });
    }
    return () => controller.abort();
  }, [search, season, ids.length, invalid, retry]);

  useEffect(() => {
    if (!focusResults.current || !result || (!candidates && !searchError))
      return;
    focusResults.current = false;
    const overview = document.getElementById("comparison-overview");
    overview?.focus({ preventScroll: true });
    overview?.scrollIntoView({ block: "start" });
  }, [result, candidates, searchError]);

  function changeSport(value: Sport) {
    setSport(value);
    setAssetType("ATHLETE");
    setSeason("");
    setFrom("");
    setThrough("");
    setSeasons([]);
    setIds([]);
    setQuery("");
    setSearchOffset(0);
  }

  return (
    <section aria-label="Player comparison">
      <div className="page-heading">
        <div>
          <h1>Compare players</h1>
          <p>Compare up to four selections using the same historical period.</p>
        </div>
        <button
          className="button"
          disabled={ids.length < 2 || !season || invalid}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(window.location.href);
              setCopyMessage("Comparison link copied.");
            } catch {
              setCopyMessage(
                "Copy the comparison URL from your browser address bar.",
              );
            }
          }}
        >
          Copy comparison link
        </button>
      </div>
      {copyMessage && <p role="status">{copyMessage}</p>}
      <section className="catalog">
        <div className="research-filters">
          <label>
            Sport
            <select
              value={sport}
              onChange={(e) => changeSport(e.target.value as Sport)}
            >
              <option>NFL</option>
              <option>NBA</option>
            </select>
          </label>
          <label>
            Asset type
            <select
              value={assetType}
              onChange={(e) => {
                setAssetType(e.target.value as AssetType);
                setIds([]);
                setSearchOffset(0);
                setQuery("");
              }}
            >
              <option value="ATHLETE">Individual players</option>
              {sport === "NFL" && (
                <option value="TEAM_DEFENSE">Team D/ST</option>
              )}
            </select>
          </label>
          <label>
            Season
            <select
              value={season}
              disabled={!seasons.length}
              onChange={(e) => {
                setSeason(e.target.value);
                setFrom("");
                setThrough("");
              }}
            >
              {!seasons.length && (
                <option value={season}>Loading seasons</option>
              )}
              {seasons.map((s) => (
                <option key={s} value={s}>
                  {sport === "NBA" ? `${s}–${String(s + 1).slice(-2)}` : s}
                </option>
              ))}
            </select>
          </label>
          <label>
            Phase
            <select value={phase} onChange={(e) => setPhase(e.target.value)}>
              <option value="REG">Regular season</option>
              <option value="POST">Postseason</option>
            </select>
          </label>
          <DateRange
            from={from}
            through={through}
            onChange={(a, b) => {
              setFrom(a);
              setThrough(b);
            }}
          />
        </div>
        {invalid && <p role="alert">Start date must not follow end date.</p>}
        {statusError && (
          <p role="alert">
            Could not load supported seasons.{" "}
            <button className="button" onClick={() => setRetry((n) => n + 1)}>
              Retry seasons
            </button>
          </p>
        )}
        <div className="research-filters">
          <label>
            Find players to compare
            <input
              value={query}
              maxLength={150}
              onChange={(e) => {
                setQuery(e.target.value);
                setSearchOffset(0);
              }}
              placeholder="Name or alias"
            />
          </label>
        </div>
        {ids.length >= 2 && result && (
          <div className="comparison-shortcut">
            <button
              type="button"
              className="button primary"
              onClick={() => {
                const table = document.getElementById("comparison-results");
                table?.focus({ preventScroll: true });
                table?.scrollIntoView({ block: "start" });
              }}
            >
              View comparison ({ids.length})
            </button>
          </div>
        )}
        <div className="table-scroll">
          <table className="research-table comparison-options">
            <caption>Matching selections</caption>
            <thead>
              <tr>
                <th>Name</th>
                <th>Team / position</th>
                <th>Identity</th>
                <th>Select</th>
              </tr>
            </thead>
            <tbody>
              {candidates?.items.map((c) => (
                <tr key={c.id}>
                  <td>
                    {c.name}
                    <small className="candidate-detail">
                      {c.team ?? "Unknown"} · {c.position ?? "Unknown"} ·{" "}
                      {c.resolution}
                    </small>
                  </td>
                  <td>
                    {c.team ?? "Unknown"} / {c.position ?? "Unknown"}
                  </td>
                  <td>{c.resolution}</td>
                  <td>
                    <button
                      className="button"
                      aria-label={`Add ${c.name} to comparison`}
                      disabled={ids.includes(c.id) || ids.length >= 4}
                      onClick={() => {
                        setNames((previous) => ({
                          ...previous,
                          [c.id]: c.name,
                        }));
                        setIds((previous) => [...previous, c.id]);
                      }}
                    >
                      {ids.includes(c.id) ? "Selected" : "Add"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {searchError ? (
          <p role="alert">
            Search unavailable.{" "}
            <button className="button" onClick={() => setRetry((n) => n + 1)}>
              Retry search
            </button>
          </p>
        ) : !candidates ? (
          <p role="status">Searching…</p>
        ) : !candidates.total ? (
          <p>No matching selections.</p>
        ) : (
          <div className="pagination">
            <button
              className="button"
              disabled={!searchOffset}
              onClick={() => setSearchOffset((n) => Math.max(0, n - 8))}
            >
              Previous results
            </button>
            <span>
              {searchOffset + 1}–{Math.min(searchOffset + 8, candidates.total)}{" "}
              of {candidates.total}
            </span>
            <button
              className="button"
              disabled={searchOffset + 8 >= candidates.total}
              onClick={() => setSearchOffset((n) => n + 8)}
            >
              Next results
            </button>
          </div>
        )}
        <div className="research-filters" aria-label="Selected players">
          {ids.map((id, index) => (
            <button
              key={id}
              className="button"
              onClick={() =>
                setIds((previous) => previous.filter((value) => value !== id))
              }
            >
              Remove{" "}
              {result?.items.find((row) => row.selection === id)?.name ??
                names[id] ??
                `selection ${index + 1}`}
            </button>
          ))}
        </div>
      </section>
      {ids.length < 2 && <p>Add at least two selections to compare.</p>}
      {error ? (
        <p role="alert">
          Could not compare these selections. Check their identity and sport,
          then retry.{" "}
          <button className="button" onClick={() => setRetry((n) => n + 1)}>
            Retry comparison
          </button>
        </p>
      ) : ids.length > 0 && !result && !invalid && !statusError ? (
        <p role="status">Loading comparison…</p>
      ) : (
        result && (
          <ComparisonTable
            key={search}
            result={result}
            sport={sport}
            season={Number(season)}
            phase={phase}
            from={from}
            through={through}
          />
        )
      )}
    </section>
  );
}

function ComparisonTable({
  result,
  sport,
  season,
  phase,
  from,
  through,
}: {
  result: Result;
  sport: Sport;
  season: number;
  phase: string;
  from: string;
  through: string;
}) {
  const league = useLeagueResearch(sport, season);
  const { context, team } = league;
  const selections = result.items.map((row) => {
    const id = row.resolved_selection.startsWith("athlete:")
      ? row.resolved_selection.slice("athlete:".length)
      : null;
    return { row, badge: league.asset(id) };
  });
  const pickups = [];
  const roster = [];
  for (const { row, badge } of selections) {
    if (!badge?.evidence) continue;
    const choice = { id: badge.evidence.asset_id, name: row.name };
    if (badge.status === "owned" && badge.evidence.on_my_team)
      roster.push(choice);
    if (badge.status === "available" || badge.status === "waivers")
      pickups.push(choice);
  }
  const rates = Object.keys(result.items[0]?.summary.rates ?? {});
  const advanced = [
    ...new Set(
      result.items.flatMap((item) =>
        Object.keys(item.summary.advanced_metrics ?? {}),
      ),
    ),
  ];
  const shares = [
    ...new Set(
      result.items.flatMap((item) =>
        Object.keys(item.summary.opportunity_shares ?? {}),
      ),
    ),
  ];
  return (
    <section
      className="catalog"
      id="comparison-overview"
      tabIndex={-1}
      aria-label="Historical comparison"
    >
      <div className="catalog-title">
        <h2>Historical comparison</h2>
      </div>
      {result.items.length >= 2 && (
        <div className="comparison-league">
          <LeagueControls league={league} />
          {context?.provider_status === "unchecked" && phase === "REG" && (
            <p className="fine-print">
              Check availability to preview a swap between a roster player and a
              pickup. Only resolved selections can be matched to your league.
            </p>
          )}
          {team &&
            context?.snapshot_id &&
            context.freshness === "fresh" &&
            context.coverage === "complete_league" &&
            context.provider_status === "checked" &&
            (phase === "REG" ? (
              <SelectedMovePreview
                managedId={team.id}
                snapshotId={context.snapshot_id}
                offset={league.scan?.offset ?? 0}
                pickups={pickups}
                roster={roster}
                from={from}
                through={through}
              />
            ) : (
              <p className="fine-print">
                Select regular season to preview a roster move.
              </p>
            ))}
        </div>
      )}
      <p className="coverage-note">
        Each metric shows total and per-game average across {result.denominator}
        . Coverage shows games with the metric / selected games. Percentages use
        combined makes and attempts. Missing values display as —.
      </p>
      <div
        id="comparison-results"
        className="table-scroll comparison-results"
        role="region"
        aria-label="Comparison results"
        tabIndex={0}
      >
        <table
          className="research-table"
          style={{ minWidth: `${7 + result.items.length * 6.5}rem` }}
        >
          <caption>Side-by-side statistics</caption>
          <thead>
            <tr>
              <th scope="col">Metric</th>
              {result.items.map((row) => (
                <th scope="col" key={row.selection}>
                  {row.name}
                  <br />
                  <small>{row.identity_status}</small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {context && result.items.length >= 2 && (
              <tr>
                <th scope="row">League status</th>
                {selections.map(({ row, badge }) => (
                  <td key={row.selection}>
                    <LeagueBadge badge={badge} />
                  </td>
                ))}
              </tr>
            )}
            <tr>
              <th scope="row">Games</th>
              {result.items.map((row) => (
                <td key={row.selection}>{row.summary.logs}</td>
              ))}
            </tr>
            <tr>
              <th scope="row">Observed period</th>
              {result.items.map((row) => (
                <td key={row.selection}>
                  {row.summary.period_start ?? "—"} –{" "}
                  {row.summary.period_end ?? "—"}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">Source / refresh</th>
              {result.items.map((row) => (
                <td key={row.selection}>
                  {row.reason ?? row.source_status?.source ?? "Unknown"}
                  <br />
                  {row.source_status?.freshness ?? "Unknown"}
                  <br />
                  {row.source_status?.last_successful_run?.ended_at
                    ? new Date(
                        row.source_status.last_successful_run.ended_at,
                      ).toLocaleString()
                    : "Refresh time unknown"}
                </td>
              ))}
            </tr>
            {result.metrics.map((key) => (
              <tr key={key}>
                <th scope="row">{metricLabel(key)}</th>
                {result.items.map((row) => (
                  <td key={row.selection}>
                    <strong>{number(row.summary.stats[key])}</strong>
                    <br />
                    <small>{number(row.summary.averages[key])} / game</small>
                    <br />
                    <small>
                      {row.summary.coverage[key]?.observed ?? 0}/
                      {row.summary.logs} games
                    </small>
                  </td>
                ))}
              </tr>
            ))}
            {rates.map((key) => (
              <tr key={key}>
                <th scope="row">{metricLabel(key)}</th>
                {result.items.map((row) => {
                  const rate = row.summary.rates[key];
                  return (
                    <td key={row.selection}>
                      {rate?.value == null ? "—" : number(rate.value) + "%"}
                      <br />
                      <small>
                        {number(rate?.numerator)} / {number(rate?.denominator)}
                      </small>
                    </td>
                  );
                })}
              </tr>
            ))}
            {advanced.map((key) => (
              <tr key={key}>
                <th scope="row">
                  {result.items.find(
                    (item) => item.summary.advanced_metrics?.[key],
                  )?.summary.advanced_metrics?.[key]?.label ?? metricLabel(key)}
                </th>
                {result.items.map((row) => {
                  const metric = row.summary.advanced_metrics?.[key];
                  return (
                    <td key={row.selection} title={advancedEvidence(metric)}>
                      <strong>{advancedValue(metric)}</strong>
                      <br />
                      <small>
                        {metric?.sample_count ?? 0}/
                        {metric?.expected_count ?? row.summary.logs} games
                      </small>
                      <br />
                      <small>
                        {number(metric?.numerator)} /{" "}
                        {number(metric?.denominator)}
                      </small>
                    </td>
                  );
                })}
              </tr>
            ))}
            {shares.map((key) => (
              <tr key={key}>
                <th scope="row">{metricLabel(key)} %</th>
                {result.items.map((row) => {
                  const share = row.summary.opportunity_shares?.[key];
                  return (
                    <td key={row.selection}>
                      <strong>
                        {share?.value == null ? "—" : `${number(share.value)}%`}
                      </strong>
                      <br />
                      <small>
                        {share?.valid_logs ?? 0}/
                        {share?.expected_logs ?? row.summary.logs} paired games
                      </small>
                      <br />
                      <small>
                        {number(share?.numerator)} /{" "}
                        {number(share?.denominator)}
                      </small>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine-print">
        Historical values use the latest corrected source snapshot.
      </p>
    </section>
  );
}
