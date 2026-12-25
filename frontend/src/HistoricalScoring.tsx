import { useState } from "react";
import { profileRequest } from "./profileApi";

interface Scoring {
  status: "available" | "incomplete" | "unavailable";
  player_name: string;
  season: number;
  settings_version: number;
  scoring_source: "manual" | "yahoo" | "sleeper" | "espn";
  scoring_format: "points" | "categories" | "rotisserie" | null;
  games_observed: number;
  nba_games_excluded: number;
  complete_games: number | null;
  points_total: number | null;
  points_average: number | null;
  issues: string[];
  games: {
    game_id: string;
    gameday: string;
    week: number | null;
    opponent: string;
    points: number | null;
    missing_stats: string[];
    contributions: { rule: string; stat: string; points: number }[];
  }[];
  categories: {
    key: string;
    stat: string | null;
    value: number | null;
    direction: "higher" | "lower" | null;
    unit: "percent" | "total";
    numerator: number | null;
    denominator: number | null;
    games_observed: number;
  }[];
}

const sources = {
  manual: "Manual import",
  sleeper: "Sleeper",
  espn: "ESPN",
  yahoo: "Yahoo",
};
function amount(value: number | null) {
  return value === null
    ? "Unavailable"
    : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export default function HistoricalScoring({
  managedId,
  snapshotId,
  players,
}: {
  managedId: string;
  snapshotId: string;
  players: { name: string; canonical_id: string | null }[];
}) {
  const linked = players.filter((player) => player.canonical_id !== null);
  const [asset, setAsset] = useState(linked[0]?.canonical_id ?? "");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Scoring | null>(null);
  const invalidDates = Boolean(from && to && from > to);

  async function load() {
    setBusy(true);
    setError("");
    setResult(null);
    const params = new URLSearchParams({
      asset_id: asset,
      snapshot_id: snapshotId,
    });
    if (from) params.set("date_from", from);
    if (to) params.set("date_to", to);
    try {
      setResult(
        await profileRequest<Scoring>(
          `/managed-teams/${managedId}/historical-scoring?${params}`,
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not load historical scoring.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <section
      className="catalog team-roster"
      aria-label="Historical league scoring"
    >
      <div className="section-heading">
        <h2>Historical league scoring</h2>
      </div>
      <p className="fine-print">
        Applies the roster snapshot’s scoring settings to observed
        regular-season games.
      </p>
      {linked.length ? (
        <div className="research-filters">
          <label>
            Roster player
            <select
              disabled={busy}
              value={asset}
              onChange={(e) => {
                setAsset(e.target.value);
                setResult(null);
                setError("");
              }}
            >
              {linked.map((player) => (
                <option
                  key={player.canonical_id}
                  value={player.canonical_id ?? ""}
                >
                  {player.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            From date
            <input
              type="date"
              value={from}
              max={to || undefined}
              disabled={busy}
              onChange={(e) => {
                setFrom(e.target.value);
                setResult(null);
                setError("");
              }}
            />
          </label>
          <label>
            Through date
            <input
              type="date"
              value={to}
              min={from || undefined}
              disabled={busy}
              onChange={(e) => {
                setTo(e.target.value);
                setResult(null);
                setError("");
              }}
            />
          </label>
          <button
            className="button"
            disabled={busy || !asset || invalidDates}
            onClick={() => void load()}
          >
            Calculate historical scoring
          </button>
        </div>
      ) : (
        <p className="table-state">
          A matched roster player is needed to look up historical games.
        </p>
      )}
      {invalidDates && (
        <p role="alert">From date must be on or before through date.</p>
      )}
      {busy && <p role="status">Calculating historical scoring…</p>}
      {error && (
        <p role="alert" className="import-error">
          {error}
        </p>
      )}
      {result && (
        <>
          <h3>{result.player_name}</h3>
          <p className="fine-print">
            {result.season} · {sources[result.scoring_source]} settings v
            {result.settings_version} · {result.games_observed} observed games
          </p>
          {result.nba_games_excluded > 0 && (
            <p className="fine-print">
              {result.nba_games_excluded} logs excluded for DNP or unknown
              participation.
            </p>
          )}
          {result.issues.length > 0 && (
            <details className="explanation" open>
              <summary>Scoring gaps</summary>
              <ul>
                {result.issues.map((issue) => (
                  <li key={issue}>{issue}</li>
                ))}
              </ul>
            </details>
          )}
          {result.scoring_format === "points" && (
            <>
              <div className="roster-summary">
                <div>
                  <span>Points across observed games</span>
                  <strong>{amount(result.points_total)}</strong>
                </div>
                <div>
                  <span>Average per game</span>
                  <strong>{amount(result.points_average)}</strong>
                </div>
                <div>
                  <span>Fully scored games</span>
                  <strong>
                    {result.complete_games ?? 0} / {result.games_observed}
                  </strong>
                </div>
              </div>
              {!!result.games.length && (
                <div className="table-scroll">
                  <table className="research-table">
                    <thead>
                      <tr>
                        <th>Game date</th>
                        <th>Opponent</th>
                        <th>League points</th>
                        <th>Rule evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.games.map((game) => (
                        <tr key={game.game_id}>
                          <td>
                            {game.gameday}
                            {game.week !== null ? ` · W${game.week}` : ""}
                          </td>
                          <td>{game.opponent}</td>
                          <td>{amount(game.points)}</td>
                          <td>
                            <details>
                              <summary>View contributions</summary>
                              {!!game.missing_stats.length && (
                                <p>Missing {game.missing_stats.join(", ")}</p>
                              )}
                              <ul>
                                {game.contributions.map((item, index) => (
                                  <li key={`${item.rule}-${index}`}>
                                    {item.rule} ·{" "}
                                    {item.stat.replaceAll("_", " ")} ·{" "}
                                    {amount(item.points)}
                                  </li>
                                ))}
                              </ul>
                            </details>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
          {!!result.categories.length && (
            <div className="table-scroll">
              <table className="research-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Direction</th>
                    <th>Contribution</th>
                    <th>Games with evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {result.categories.map((category) => (
                    <tr key={category.key}>
                      <td>{category.key}</td>
                      <td>{category.direction ?? "Unknown"}</td>
                      <td>
                        {amount(category.value)}
                        {category.value !== null && category.unit === "percent"
                          ? "%"
                          : ""}
                        {category.numerator !== null && (
                          <small>
                            {" "}
                            · {category.numerator}/{category.denominator}
                          </small>
                        )}
                      </td>
                      <td>
                        {category.games_observed} / {result.games_observed}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
