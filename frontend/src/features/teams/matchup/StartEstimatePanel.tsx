import { useState } from "react";
import type { Check } from "../handoff/manualPlans";
import { profileRequest } from "../profileApi";

interface Estimate {
  status: "estimated" | "blocked" | "needs_evidence" | "needs_waiver_date";
  effective_on: string | null;
  pickup_team?: string | null;
  drop_team?: string | null;
  pickup_starts: number | null;
  drop_starts: number | null;
  checks: Check[];
  days: {
    date: string;
    pickup: "fits" | "full" | "off";
    drop: "fits" | "full" | "off";
  }[];
}

const labels = {
  fits: "Start fits",
  full: "Slots full",
  off: "No scheduled game",
};

export default function StartEstimatePanel({
  managedId,
  snapshotId,
  addId,
  dropId,
  from,
  through,
  offset,
  waivers,
  onUse,
}: {
  managedId: string;
  snapshotId: string;
  addId: string;
  dropId: string;
  from: string;
  through: string;
  offset: number;
  waivers: boolean;
  onUse: (
    added: number,
    dropped: number,
    effectiveOn: string | undefined,
  ) => void;
}) {
  const [availableOn, setAvailableOn] = useState("");
  const [result, setResult] = useState<Estimate | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function estimate() {
    setBusy(true);
    setError("");
    setResult(null);
    const query = new URLSearchParams({
      snapshot_id: snapshotId,
      add_id: addId,
      drop_id: dropId,
      date_from: from,
      date_to: through,
      availability_offset: String(offset),
    });
    if (availableOn) query.set("available_on", availableOn);
    try {
      setResult(
        await profileRequest<Estimate>(
          `/managed-teams/${managedId}/start-estimate?${query}`,
        ),
      );
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Could not estimate usable starts.",
      );
    } finally {
      setBusy(false);
    }
  }

  const added = result?.pickup_starts ?? null;
  const dropped = result?.drop_starts ?? null;
  return (
    <details className="explanation">
      <summary>Estimate usable starts</summary>
      <p className="fine-print">
        Uses the imported NBA schedule and eligible roster slots. Enter the
        first usable date to count today's games if the pickup can start today.
        Confirm the estimate against your fantasy lineup.
      </p>
      <div className="research-filters">
        <label>
          {waivers
            ? "First usable date after waivers"
            : "First usable date (optional)"}
          <input
            type="date"
            value={availableOn}
            disabled={busy}
            onChange={(event) => {
              setAvailableOn(event.target.value);
              setResult(null);
              setError("");
            }}
          />
        </label>
        <button
          type="button"
          className="button"
          disabled={
            busy ||
            !from ||
            !through ||
            from > through ||
            (waivers && !availableOn)
          }
          onClick={() => void estimate()}
        >
          Check schedule and lineup fit
        </button>
      </div>
      {(!from || !through) && <p>Set both matchup dates to estimate starts.</p>}
      {busy && <p role="status">Checking lineup openings…</p>}
      {error && <p role="alert">{error}</p>}
      {result && (
        <>
          <ul>
            {result.checks
              .filter((check) => check.state !== "verified")
              .map((check) => (
                <li key={check.key}>{check.detail}</li>
              ))}
          </ul>
          {result.status === "estimated" &&
            added !== null &&
            dropped !== null && (
              <>
                <p>
                  {added} potential pickup starts · {dropped} potential starts
                  lost{result.effective_on && ` · From ${result.effective_on}`}
                </p>
                {result.days.length > 0 && (
                  <div className="table-scroll">
                    <table className="research-table">
                      <caption>Potential starts after the swap date</caption>
                      <thead>
                        <tr>
                          <th scope="col">Date</th>
                          <th scope="col">
                            Pickup
                            {result.pickup_team && ` (${result.pickup_team})`}
                          </th>
                          <th scope="col">
                            Drop{result.drop_team && ` (${result.drop_team})`}
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.days.map((day) => (
                          <tr key={day.date}>
                            <th scope="row">{day.date}</th>
                            <td>{labels[day.pickup]}</td>
                            <td>{labels[day.drop]}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <button
                  type="button"
                  className="button"
                  onClick={() =>
                    onUse(added, dropped, result.effective_on ?? undefined)
                  }
                >
                  Use estimated starts
                </button>
              </>
            )}
        </>
      )}
    </details>
  );
}
