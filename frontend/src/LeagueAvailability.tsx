import { useState } from "react";
import { profileRequest } from "./profileApi";
import { YahooAttribution } from "./YahooConnection";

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

export function LeagueAvailability({
  managedId,
  provider,
}: {
  managedId: string;
  provider: "yahoo" | "espn";
}) {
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
          `/${provider}/managed-teams/${managedId}/availability?status=${status}&offset=${offset}`,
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
      aria-label={`${provider === "yahoo" ? "Yahoo" : "ESPN"} player availability`}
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
      {provider === "yahoo" && <YahooAttribution />}
    </section>
  );
}
