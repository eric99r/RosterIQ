import { useEffect, useState } from "react";
import {
  getJson,
  listPlayers,
  rosterLabels,
  rosterLabel,
  type PlayerPage,
  type Sport,
} from "../../shared/api";
import PlayerDetails from "./PlayerDetails";
import { Icon, Position } from "../../shared/SportsUI";
const format = (value: number) => value.toLocaleString();
export default function Catalog({ onReload }: { onReload: () => void }) {
  const [sport, setSport] = useState<Sport | "">("");
  const [rosterStatus, setRosterStatus] = useState("");
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<PlayerPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [counts, setCounts] = useState<{
    all: number;
    nfl: number;
    nba: number;
  } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    if (input.trim() === query) return;
    const timer = setTimeout(() => {
      setQuery(input.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [input, query]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(false);
    listPlayers(sport, query, offset, controller.signal, rosterStatus)
      .then(setPage)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [sport, query, offset, refresh, rosterStatus]);

  useEffect(() => {
    const controller = new AbortController();
    setCounts(null);
    Promise.all(
      ["", "NFL", "NBA"].map((value) =>
        getJson<PlayerPage>(
          `/api/v1/players?limit=1&fantasy_only=true${value ? `&sport=${value}` : ""}`,
          controller.signal,
        ),
      ),
    )
      .then(([all, nfl, nba]) =>
        setCounts({ all: all.total, nfl: nfl.total, nba: nba.total }),
      )
      .catch(() => {
        /* Catalog remains usable when summary requests fail. */
      });
    return () => controller.abort();
  }, [refresh]);

  const chooseSport = (value: Sport | "") => {
    setSport(value);
    setOffset(0);
  };
  const clear = () => {
    setInput("");
    setQuery("");
    setSport("");
    setRosterStatus("");
    setOffset(0);
  };
  const hasFilters = !!(sport || input || rosterStatus);

  const reload = () => {
    setRefresh((v) => v + 1);
    onReload();
  };
  return (
    <>
      <section className="page-heading">
        <div>
          <h1>Player catalog</h1>
          <p>
            Browse provider records or{" "}
            <a href="#discover">explore season stats →</a>
          </p>
        </div>
        <button className="button" onClick={reload}>
          <Icon name="refresh" /> Refresh catalog
        </button>
      </section>
      <section className="stats" aria-label="Catalog summary">
        {(["", "NFL", "NBA"] as const).map((value) => {
          const kind =
            value === "NFL" ? "nfl" : value === "NBA" ? "nba" : "catalog";
          const count = counts?.[kind === "catalog" ? "all" : kind];
          return (
            <button
              key={kind}
              className={"stat-card " + kind + "-card"}
              aria-label={value || "All sports"}
              aria-pressed={sport === value}
              onClick={() => chooseSport(value)}
            >
              <span>{value || "All sports"}</span>
              <strong>{count == null ? "—" : format(count)}</strong>
              <Icon name={kind} />
            </button>
          );
        })}
      </section>
      <section className="catalog directory" aria-label="Player directory">
        <div className="toolbar">
          <div className="search-field">
            <Icon name="search" />
            <input
              aria-label="Search players by name"
              placeholder="Search players by name…"
              value={input}
              maxLength={150}
              onChange={(event) => setInput(event.target.value)}
            />
            {input && (
              <button aria-label="Clear search" onClick={() => setInput("")}>
                ×
              </button>
            )}
          </div>
          <div className="research-filters">
            <label>
              Roster status
              <select
                value={rosterStatus}
                onChange={(e) => {
                  setRosterStatus(e.target.value);
                  setOffset(0);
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
          </div>
        </div>
        <div className="result-meta">
          <span aria-live="polite">
            {loading
              ? "Loading players…"
              : error
                ? "Catalog unavailable"
                : `${format(page?.total ?? 0)} ${hasFilters ? "matching players" : "players"}`}
          </span>
          {hasFilters && (
            <button className="text-button" onClick={clear}>
              Clear filters
            </button>
          )}
        </div>
        {loading ? (
          <div className="table-state" role="status">
            <span className="spinner" />
            Loading your player catalog…
          </div>
        ) : error ? (
          <div className="table-state" role="alert">
            <span className="state-symbol">↻</span>
            <h3>Couldn’t load the catalog.</h3>
            <p>Check the backend connection and try again.</p>
            <button className="button" onClick={reload}>
              Try again
            </button>
          </div>
        ) : page?.items.length ? (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>PLAYER</th>
                    <th>SPORT</th>
                    <th>TEAM</th>
                    <th>POSITION</th>
                    <th>SOURCE</th>
                    <th>
                      <span className="sr-only">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((player) => (
                    <tr key={player.id}>
                      <td>
                        <button
                          className="player-name"
                          onClick={() => setSelected(player.id)}
                        >
                          <span
                            className={`avatar ${player.sport.toLowerCase()}`}
                            aria-hidden="true"
                          >
                            {player.name
                              .split(" ")
                              .map((part) => part[0])
                              .slice(0, 2)
                              .join("")}
                          </span>
                          <span>{player.name}</span>
                        </button>
                      </td>
                      <td>
                        <span
                          className={`sport-badge ${player.sport.toLowerCase()}`}
                        >
                          <Icon name={player.sport === "NFL" ? "nfl" : "nba"} />
                          {player.sport}
                        </span>
                      </td>
                      <td>
                        {player.team || (
                          <span className="muted">Not listed</span>
                        )}
                        <small className="muted" style={{ display: "block" }}>
                          {rosterLabel(
                            player.roster_status,
                            player.roster_freshness,
                          )}
                          {player.sport === "NBA" ? " · Historical team" : ""}
                        </small>
                      </td>
                      <td>
                        <Position value={player.position} />
                      </td>
                      <td>
                        <span className="source">{player.provider}</span>
                      </td>
                      <td>
                        <button
                          className="row-arrow"
                          aria-label={`View ${player.name}`}
                          onClick={() => setSelected(player.id)}
                        >
                          ›
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination">
              <span>
                Showing{" "}
                <strong>
                  {format(offset + 1)}–{format(offset + page.items.length)}
                </strong>{" "}
                of <strong>{format(page.total)}</strong>
              </span>
              <div>
                <button
                  className="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((value) => Math.max(0, value - 20))}
                >
                  ← Previous
                </button>
                <button
                  className="button"
                  disabled={offset + page.limit >= page.total}
                  onClick={() => setOffset((value) => value + 20)}
                >
                  Next →
                </button>
              </div>
            </div>
          </>
        ) : (
          <div className="table-state">
            <span className="state-symbol">⌕</span>
            <h3>
              {hasFilters
                ? "No players match your search."
                : "A fresh start for your roster."}
            </h3>
            <p>
              {hasFilters
                ? "Try another name or choose a different sport."
                : "Import a player catalog to start exploring."}
            </p>
            {hasFilters && (
              <button className="button" onClick={clear}>
                Clear filters
              </button>
            )}
          </div>
        )}
      </section>
      {selected && (
        <PlayerDetails
          key={selected}
          id={selected}
          onClose={() => setSelected(null)}
        />
      )}
    </>
  );
}
