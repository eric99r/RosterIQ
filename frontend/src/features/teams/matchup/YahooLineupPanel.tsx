import { useState } from "react";
import { profileRequest } from "../profileApi";

const assignments = {
  starter: "Starting slot",
  bench: "Bench",
  injured: "Injury slot",
  other: "Other",
};

interface Lineup {
  lineup_date: string;
  observed_at: string;
  team_name: string;
  entries: {
    provider_player_id: string;
    name: string;
    slot: string | null;
    slot_kind: keyof typeof assignments;
  }[];
}

export default function YahooLineupPanel({
  managedId,
  from,
  through,
}: {
  managedId: string;
  from: string;
  through: string;
}) {
  const [day, setDay] = useState(from);
  const [lineup, setLineup] = useState<Lineup | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const validDay =
    day && (!from || day >= from) && (!through || day <= through);

  async function load() {
    setBusy(true);
    setError("");
    setLineup(null);
    const query = new URLSearchParams({ lineup_date: day });
    try {
      setLineup(
        await profileRequest<Lineup>(
          `/yahoo/managed-teams/${managedId}/lineup?${query}`,
        ),
      );
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Could not load the Yahoo lineup.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="explanation">
      <summary>Check Yahoo lineup by date</summary>
      <p className="fine-print">
        Review your assigned fantasy slots before confirming usable starts.
        Check game and lock status in Yahoo Fantasy.
      </p>
      <div className="research-filters">
        <label>
          Yahoo lineup date
          <input
            type="date"
            value={day}
            min={from || undefined}
            max={through || undefined}
            disabled={busy}
            onChange={(event) => {
              setDay(event.target.value);
              setLineup(null);
              setError("");
            }}
          />
        </label>
        <button
          type="button"
          className="button"
          disabled={busy || !validDay}
          onClick={() => void load()}
        >
          Load Yahoo lineup
        </button>
      </div>
      {busy && <p role="status">Loading the Yahoo lineup…</p>}
      {error && <p role="alert">{error}</p>}
      {lineup && (
        <>
          <p className="fine-print">
            Checked {new Date(lineup.observed_at).toLocaleString()}
          </p>
          {lineup.entries.length ? (
            <div className="table-scroll">
              <table className="research-table">
                <caption>
                  {lineup.team_name} · {lineup.lineup_date}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Player</th>
                    <th scope="col">Fantasy slot</th>
                    <th scope="col">Assignment</th>
                  </tr>
                </thead>
                <tbody>
                  {lineup.entries.map((entry) => (
                    <tr key={entry.provider_player_id}>
                      <th scope="row">{entry.name}</th>
                      <td>{entry.slot ?? "Unavailable"}</td>
                      <td>
                        {entry.slot ? assignments[entry.slot_kind] : "Unknown"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>Yahoo returned an empty lineup for {lineup.lineup_date}.</p>
          )}
        </>
      )}
    </details>
  );
}
