import { useEffect, useState } from "react";
import { callbackMessages, profileRequest } from "./profileApi";

interface Connection {
  account_id: string;
  display_name: string | null;
  status: "connected" | "reconnect_required";
}
interface ConnectionStatus {
  configured: boolean;
  connections: Connection[];
}
interface YahooTeam {
  league_key: string;
  team_key: string;
  league_name: string;
  team_name: string;
  season: number;
  size: number;
}
interface Preview {
  teams: number;
  entries: number;
  unresolved: number;
  missing_settings: string[];
  roster_date: string | null;
}
interface Availability {
  items: {
    provider_player_id: string;
    name: string;
    eligible_positions: string[] | null;
    status: string | null;
  }[];
  status: "free_agent" | "waivers";
  offset: number;
  next_offset: number | null;
  observed_at: string;
}

export function YahooAttribution() {
  return (
    <p className="fine-print">
      <a
        href="https://basketball.fantasysports.yahoo.com/"
        target="_blank"
        rel="noreferrer"
      >
        Fantasy data provided by Yahoo Fantasy
      </a>
    </p>
  );
}

export function YahooPanel({
  onApplied,
  onClose,
  callbackResult,
}: {
  onApplied: (id: string) => void;
  onClose: () => void;
  callbackResult: string;
}) {
  const [status, setStatus] = useState<ConnectionStatus | null>(null);
  const [accountId, setAccountId] = useState("");
  const [season, setSeason] = useState(() => {
    const today = new Date();
    return today.getFullYear() - (today.getMonth() < 8 ? 1 : 0);
  });
  const [teams, setTeams] = useState<YahooTeam[] | null>(null);
  const [teamKey, setTeamKey] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const current = status?.connections.find(
    (connection) => connection.account_id === accountId,
  );
  const selected = teams?.find((team) => team.team_key === teamKey);

  useEffect(() => {
    let active = true;
    profileRequest<ConnectionStatus>("/yahoo/status")
      .then((result) => {
        if (active) {
          setStatus(result);
          setAccountId(result.connections[0]?.account_id ?? "");
        }
      })
      .catch((err) => {
        if (active)
          setError(
            err instanceof Error
              ? err.message
              : "Could not load Yahoo connections.",
          );
      });
    return () => {
      active = false;
    };
  }, []);

  function resetTeams() {
    setTeams(null);
    setTeamKey("");
    setPreview(null);
    setError("");
  }
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Yahoo request failed.");
      // Expiration can occur during any authenticated read.
      try {
        setStatus(await profileRequest<ConnectionStatus>("/yahoo/status"));
      } catch {
        // Keep the original request error.
      }
    } finally {
      setBusy(false);
    }
  }
  async function authorize() {
    const result = await profileRequest<{ authorization_url: string }>(
      "/yahoo/authorize",
      {},
    );
    window.location.assign(result.authorization_url);
  }
  async function disconnect() {
    await profileRequest<void>(`/yahoo/accounts/${accountId}/disconnect`, {});
    resetTeams();
    const result = await profileRequest<ConnectionStatus>("/yahoo/status");
    setStatus(result);
    setAccountId(result.connections[0]?.account_id ?? "");
  }
  async function discover() {
    resetTeams();
    const result = await profileRequest<YahooTeam[]>("/yahoo/teams", {
      account_id: accountId,
      season,
    });
    setTeams(result);
    setTeamKey(result[0]?.team_key ?? "");
  }
  async function sync(apply: boolean) {
    if (!selected) return;
    const data = {
      account_id: accountId,
      season,
      league_key: selected.league_key,
      team_key: selected.team_key,
    };
    if (apply) {
      const result = await profileRequest<{ managed_team_id: string }>(
        "/yahoo/sync",
        data,
      );
      onApplied(result.managed_team_id);
    } else {
      setPreview(null);
      setPreview(await profileRequest<Preview>("/yahoo/preview", data));
    }
  }
  return (
    <section className="catalog team-import" aria-label="Connect Yahoo">
      <div className="section-heading">
        <h2>Connect Yahoo NBA</h2>
        <button className="button" disabled={busy} onClick={onClose}>
          Close Yahoo connection
        </button>
      </div>
      {callbackResult && (
        <p role={callbackResult === "connected" ? "status" : "alert"}>
          {callbackMessages[callbackResult]}
        </p>
      )}
      {status === null && !error && (
        <p role="status">Checking Yahoo configuration…</p>
      )}
      {status && !status.configured && (
        <p className="coverage-note">
          An approved Yahoo Fantasy Sports app and local OAuth configuration are
          required.{" "}
          <a
            href="https://sports.yahoo.com/developer/access/"
            target="_blank"
            rel="noreferrer"
          >
            Apply for API access
          </a>
          .
        </p>
      )}
      {status && (
        <div className="research-filters">
          <button
            className="button primary"
            disabled={busy || !status.configured}
            onClick={() => void run(authorize)}
          >
            {current?.status === "reconnect_required"
              ? "Reconnect Yahoo"
              : "Authorize Yahoo account"}
          </button>
          {!!status.connections.length && (
            <>
              <label>
                Yahoo account
                <select
                  value={accountId}
                  disabled={busy}
                  onChange={(event) => {
                    setAccountId(event.target.value);
                    resetTeams();
                  }}
                >
                  {status.connections.map((connection) => (
                    <option
                      value={connection.account_id}
                      key={connection.account_id}
                    >
                      {connection.display_name ?? "Yahoo account"} ·{" "}
                      {connection.account_id.slice(0, 8)}
                      {connection.status === "reconnect_required"
                        ? " · Reconnect required"
                        : ""}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="button"
                disabled={busy || !current}
                onClick={() => void run(disconnect)}
              >
                Disconnect Yahoo
              </button>
            </>
          )}
        </div>
      )}
      {current?.status === "reconnect_required" && (
        <p role="alert" className="coverage-note">
          Access expired. Reconnect your Yahoo account to sync again. Your saved
          roster remains available.
        </p>
      )}
      {current?.status === "connected" && status?.configured && (
        <div className="research-filters">
          <label>
            NBA season (starting year)
            <input
              type="number"
              min={1900}
              max={2100}
              value={season}
              disabled={busy}
              onChange={(event) => {
                setSeason(Number(event.target.value));
                resetTeams();
              }}
            />
          </label>
          <button
            className="button"
            disabled={busy}
            onClick={() => void run(discover)}
          >
            Find Yahoo teams
          </button>
        </div>
      )}
      {teams?.length === 0 && (
        <p>No managed NBA teams found for this season.</p>
      )}
      {!!teams?.length && (
        <div className="research-filters">
          <label>
            Yahoo team
            <select
              value={teamKey}
              disabled={busy}
              onChange={(event) => {
                setTeamKey(event.target.value);
                setPreview(null);
              }}
            >
              {teams.map((team) => (
                <option value={team.team_key} key={team.team_key}>
                  {team.team_name} · {team.league_name} · {team.size} teams
                </option>
              ))}
            </select>
          </label>
          <button
            className="button"
            disabled={busy || !selected}
            onClick={() => void run(() => sync(false))}
          >
            Preview Yahoo roster
          </button>
        </div>
      )}
      {preview && (
        <>
          {preview.roster_date && (
            <p className="fine-print">Roster date {preview.roster_date}</p>
          )}
          <div className="history-cards">
            <div>
              <span>League rosters</span>
              <strong>{preview.teams}</strong>
            </div>
            <div>
              <span>Roster entries</span>
              <strong>{preview.entries}</strong>
            </div>
            <div>
              <span>Unresolved</span>
              <strong>{preview.unresolved}</strong>
            </div>
            <div>
              <span>Settings gaps</span>
              <strong>{preview.missing_settings.length}</strong>
            </div>
          </div>
          <button
            className="button primary"
            disabled={busy || current?.status !== "connected"}
            onClick={() => void run(() => sync(true))}
          >
            Connect &amp; sync Yahoo
          </button>
        </>
      )}
      {busy && <p role="status">Reading Yahoo…</p>}
      {error && (
        <p role="alert" className="import-error">
          {error}
        </p>
      )}
      <YahooAttribution />
    </section>
  );
}

export function YahooAvailability({ managedId }: { managedId: string }) {
  const [status, setStatus] = useState<"FA" | "W">("FA");
  const [page, setPage] = useState<Availability | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function load(offset: number) {
    setBusy(true);
    setError("");
    setPage(null);
    try {
      setPage(
        await profileRequest<Availability>(
          `/yahoo/managed-teams/${managedId}/availability?status=${status}&offset=${offset}`,
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Availability is unavailable.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <section
      className="catalog team-roster"
      aria-label="Yahoo player availability"
    >
      <div className="section-heading">
        <h2>League availability</h2>
      </div>
      <div className="research-filters">
        <label>
          Availability
          <select
            value={status}
            disabled={busy}
            onChange={(event) => {
              setStatus(event.target.value as "FA" | "W");
              setPage(null);
              setError("");
            }}
          >
            <option value="FA">Free agents</option>
            <option value="W">Waivers</option>
          </select>
        </label>
        <button className="button" disabled={busy} onClick={() => void load(0)}>
          Load available players
        </button>
      </div>
      {busy && <p role="status">Reading league availability…</p>}
      {error && (
        <p role="alert" className="import-error">
          {error}
        </p>
      )}
      {page && (
        <>
          <p className="fine-print">
            Observed {new Date(page.observed_at).toLocaleString()} ·{" "}
            {page.status === "free_agent" ? "Free agents" : "Waivers"}
          </p>
          {page.items.length ? (
            <div className="table-scroll">
              <table className="research-table">
                <thead>
                  <tr>
                    <th>Player</th>
                    <th>Eligibility</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((player) => (
                    <tr key={player.provider_player_id}>
                      <td>{player.name}</td>
                      <td>
                        {player.eligible_positions?.join("/") || "Unknown"}
                      </td>
                      <td>{player.status ?? "Unknown"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No players returned for this page.</p>
          )}
          <div className="team-actions">
            <button
              className="button"
              disabled={busy || page.offset === 0}
              onClick={() => void load(Math.max(0, page.offset - 25))}
            >
              Previous
            </button>
            <button
              className="button"
              disabled={busy || page.next_offset === null}
              onClick={() => void load(page.next_offset ?? 0)}
            >
              Next
            </button>
          </div>
        </>
      )}
      <YahooAttribution />
    </section>
  );
}
