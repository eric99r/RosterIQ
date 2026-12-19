import { useEffect, useRef, useState } from "react";
import { getJson, rosterLabels, rosterLabel, type Sport } from "./api";
import GameLogExplorer from "./GameLogExplorer";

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
  const research = player.sources.find((source) => source.research)?.research;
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
        <button className="button" onClick={onClose}>
          Close player
        </button>
        <h2>{player.name}</h2>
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
            {e.provider}: {e.team ?? "Team not provided"} ?{" "}
            {e.raw_status ?? "Status unavailable"} ? Active{" "}
            {e.active == null ? "unknown" : String(e.active)} ? Fetched{" "}
            {e.fetched_at ? new Date(e.fetched_at).toLocaleString() : "unknown"}
            {e.nflverse && (
              <>
                <br />
                nflverse {e.nflverse.season} week {e.nflverse.week}:{" "}
                {e.nflverse.status} ? Fetched{" "}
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
        {research ? (
          <GameLogExplorer
            sport={player.sport}
            player={research.player}
            season={research.season ?? undefined}
            defense={player.asset_type === "TEAM_DEFENSE"}
            phase="REG"
          />
        ) : (
          <p className="coverage-note">
            No verified imported game logs are linked to this athlete.
          </p>
        )}
      </div>
    </dialog>
  );
}

export default function Discovery() {
  const [sport, setSport] = useState<Sport | "">("");
  const [assetType, setAssetType] = useState("ATHLETE");
  const [q, setQ] = useState("");
  const [team, setTeam] = useState("");
  const [position, setPosition] = useState("");
  const [rosterStatus, setRosterStatus] = useState("");
  const [resolution, setResolution] = useState("all");
  const [sort, setSort] = useState("name");
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState(false);
  const [selected, setSelected] = useState<Athlete | null>(null);
  const params = new URLSearchParams({
    asset_type: assetType,
    q,
    team,
    position,
    resolution,
    roster_status: rosterStatus,
    sort,
    limit: "20",
    offset: String(offset),
    direction: sort === "name" ? "asc" : "desc",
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
          .then(setData)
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
  return (
    <>
      <section className="page-heading">
        <div>
          <p className="eyebrow">PLAYER DISCOVERY</p>
          <h1>Find the player behind the stats.</h1>
          <p>Search verified identities and source names across NBA and NFL.</p>
        </div>
        <button className="button" onClick={() => setAttempt((n) => n + 1)}>
          Reload discovery
        </button>
      </section>
      <section className="catalog" aria-label="Player discovery">
        <div className="research-filters">
          <label>
            Sport
            <select
              value={sport}
              onChange={(e) => {
                setSport(e.target.value as Sport | "");
                if (e.target.value === "NBA") setAssetType("ATHLETE");
                setOffset(0);
                setTeam("");
                setPosition("");
              }}
            >
              <option value="">All sports</option>
              <option>NFL</option>
              <option>NBA</option>
            </select>
          </label>
          <label>
            Search names or aliases
            <input
              value={q}
              maxLength={150}
              onChange={(e) => change(setQ, e.target.value)}
            />
          </label>
          <label>
            Asset type
            <select
              value={assetType}
              onChange={(e) => {
                setAssetType(e.target.value);
                setPosition("");
                setOffset(0);
              }}
            >
              <option value="ATHLETE">Individual players</option>
              {sport !== "NBA" && (
                <option value="TEAM_DEFENSE">NFL team D/ST</option>
              )}
            </select>
          </label>
          <label>
            Team abbreviation
            <input
              value={team}
              maxLength={50}
              placeholder="BOS or KC"
              onChange={(e) => change(setTeam, e.target.value)}
            />
          </label>
          <label>
            Position
            <select
              value={position}
              onChange={(e) => {
                setAssetType(
                  e.target.value === "D/ST" ? "TEAM_DEFENSE" : "ATHLETE",
                );
                change(setPosition, e.target.value);
              }}
            >
              <option value="">All positions</option>
              {sport !== "NBA" && <option>D/ST</option>}
              {[
                ...new Set([
                  ...(sport !== "NFL"
                    ? ["G", "F", "C", "PG", "SG", "SF", "PF"]
                    : []),
                  ...(sport !== "NBA"
                    ? [
                        "QB",
                        "RB",
                        "FB",
                        "WR",
                        "TE",
                        "K",
                        "P",
                        "LS",
                        "OL",
                        "OT",
                        "OG",
                        "C",
                        "T",
                        "DL",
                        "DE",
                        "DT",
                        "NT",
                        "LB",
                        "ILB",
                        "OLB",
                        "DB",
                        "CB",
                        "S",
                        "FS",
                        "SS",
                      ]
                    : []),
                ]),
              ].map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            Roster status
            <select
              value={rosterStatus}
              onChange={(e) => change(setRosterStatus, e.target.value)}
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
          <label>
            Sort players
            <select
              value={sort}
              onChange={(e) => change(setSort, e.target.value)}
            >
              <option value="name">Name A–Z</option>
              <option value="last_observed">Most recently observed</option>
            </select>
          </label>
        </div>
        <p className="coverage-note">
          Names are searchable without accents or punctuation. Only
          source-provided alternate names are supported. Position and team are
          last recorded evidence, not verified current rosters or fantasy
          eligibility.
        </p>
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
            <p aria-live="polite">
              {data.total.toLocaleString()} matching identities
            </p>
            {!data.items.length ? (
              <p className="table-state">No players match these filters.</p>
            ) : (
              <div className="table-scroll">
                <table className="research-table">
                  <caption className="sr-only">Discovered players</caption>
                  <thead>
                    <tr>
                      <th>Player</th>
                      <th>Sport</th>
                      <th>Team</th>
                      <th>Position</th>
                      <th>Identity</th>
                      <th>Last observed</th>
                      <th>Sources</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((player) => (
                      <tr key={player.id}>
                        <td>
                          <button
                            className="player-name"
                            onClick={() => setSelected(player)}
                          >
                            {player.name}
                          </button>
                        </td>
                        <td>{player.sport}</td>
                        <td>
                          {player.team ?? "Not provided"}
                          {player.asset_type !== "TEAM_DEFENSE" && (
                            <small
                              className="muted"
                              style={{ display: "block" }}
                            >
                              {rosterLabel(
                                player.roster_status,
                                player.roster_freshness,
                              )}
                              {player.last_observed_team &&
                              player.roster_status === "unknown"
                                ? " ? Historical team"
                                : ""}
                            </small>
                          )}
                        </td>
                        <td>{player.position ?? "Unknown"}</td>
                        <td>
                          {player.resolution === "resolved"
                            ? "Canonical"
                            : "Unresolved"}
                        </td>
                        <td>{player.last_observed ?? "Unknown"}</td>
                        <td>
                          {player.sources.map((s) => s.provider).join(", ")}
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
