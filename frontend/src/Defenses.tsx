import { useEffect, useState } from "react";
import { getJson } from "./api";
import GameLogExplorer from "./GameLogExplorer";

const base = "/api/v1/nfl/defenses";
const metrics = [
  ["sacks", "Sacks"],
  ["interceptions", "INT"],
  ["defensive_tds", "Def TD"],
  ["special_teams_tds", "ST TD"],
  ["safeties", "Safeties"],
  ["blocked_punts", "Punt blocks"],
  ["blocked_field_goals", "FG blocks"],
  ["blocked_extra_points", "XP blocks"],
  ["scoreboard_points_against", "Scoreboard PA"],
];
interface Page {
  source_status: {
    season: number;
    supported_seasons: number[];
    freshness: string;
    last_successful_run: { ended_at: string } | null;
  };
  items: {
    team: string;
    name: string;
    logs: number;
    stats: Record<string, number | null>;
  }[];
}
export default function Defenses({
  onPositionChange,
}: {
  onPositionChange: (position: string) => void;
}) {
  const [season, setSeason] = useState("");
  const [phase, setPhase] = useState("REG");
  const [sort, setSort] = useState("sacks");
  const [page, setPage] = useState<Page | null>(null);
  const [team, setTeam] = useState("");
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const query = new URLSearchParams({ season_type: phase, sort });
  if (season) query.set("season", season);
  const search = query.toString();
  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    setPage(null);
    getJson<Page>(base + "?" + search, controller.signal)
      .then(setPage)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [search, revision]);
  async function refresh() {
    setBusy(true);
    setMessage("");
    try {
      const res = await fetch(
        base + "/refresh?season=" + page?.source_status.season,
        { method: "POST", headers: { "X-RosterIQ-Refresh": "1" } },
      );
      if (!res.ok) {
        setMessage(
          res.status === 429
            ? "Wait one minute before refreshing again."
            : "Refresh failed. Previous data retained.",
        );
        return;
      }
      setRevision((n) => n + 1);
    } catch {
      setMessage("Could not confirm refresh. Reload to check.");
    } finally {
      setBusy(false);
    }
  }
  const status = page?.source_status;
  return (
    <section aria-label="NFL team defenses">
      <div className="page-heading">
        <h1>Defense &amp; special teams</h1>
        <button
          className="button refresh"
          disabled={!page || busy}
          onClick={refresh}
        >
          {busy ? "Refreshing…" : "Refresh D/ST"}
        </button>
      </div>
      <p>
        nflverse team totals · Last successful refresh{" "}
        {status?.last_successful_run
          ? new Date(status.last_successful_run.ended_at).toLocaleString()
          : "Unavailable"}{" "}
        · {status?.freshness}
      </p>
      {message && <p role="status">{message}</p>}
      <div className="research-filters">
        <label>
          Position
          <select
            value="D/ST"
            onChange={(e) => onPositionChange(e.target.value)}
          >
            <option value="">All positions</option>
            {["QB", "RB", "WR", "TE", "K", "D/ST"].map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          Season
          <select
            disabled={!page || busy}
            value={season || status?.season || ""}
            onChange={(e) => {
              setSeason(e.target.value);
              setMessage("");
              setTeam("");
            }}
          >
            {status?.supported_seasons.map((s) => (
              <option key={s}>{s}</option>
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
        <label>
          Sort by total
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            {metrics.map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="coverage-note">
        Scoreboard PA includes all opposing points. Fantasy scoring varies by
        league. Missing values appear as —. Only recorded games count.
      </p>
      {error ? (
        <p role="alert">
          Could not load defenses.{" "}
          <button onClick={() => setRevision((n) => n + 1)}>Retry</button>
        </p>
      ) : !page ? (
        <p role="status">Loading defenses…</p>
      ) : !status?.last_successful_run ? (
        <p>Use Refresh D/ST to import this season.</p>
      ) : (
        <>
          {team && (
            <>
              <button className="button" onClick={() => setTeam("")}>
                Close D/ST logs
              </button>
              <GameLogExplorer
                key={team + phase}
                defense
                sport="NFL"
                phase={phase}
                player={team}
                season={status.season}
                revision={revision}
              />
            </>
          )}
          <div className="table-scroll">
            <table className="research-table">
              <caption>Team D/ST season totals</caption>
              <thead>
                <tr>
                  <th>Unit</th>
                  <th>Games</th>
                  {metrics.map(([key, label]) => (
                    <th key={key}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {page.items.map((row) => (
                  <tr key={row.team}>
                    <td>
                      <button
                        className="player-name"
                        onClick={() => {
                          setTeam(row.team);
                          window.scrollTo(0, 0);
                        }}
                      >
                        {row.name}
                      </button>
                    </td>
                    <td>{row.logs}</td>
                    {metrics.map(([key]) => (
                      <td key={key}>{row.stats[key] ?? "—"}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
