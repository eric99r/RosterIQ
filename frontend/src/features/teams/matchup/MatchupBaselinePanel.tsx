import { useState } from "react";
import type { Check } from "../handoff/manualPlans";
import { profileRequest } from "../profileApi";
import { categories, type Inputs } from "./model";

type Totals = Partial<Record<keyof Inputs, number>>;

interface Team {
  name: string;
  starts: number;
  totals: Totals;
  missing_categories: string[];
}

interface Baseline {
  status: "choose_opponent" | "needs_evidence" | "estimated";
  opponents: { id: string; name: string; roster_available: boolean }[];
  checks: Check[];
  from_date: string | null;
  through_date: string | null;
  sample_from: string | null;
  sample_through: string | null;
  own: Team | null;
  opponent: Team | null;
}

function inputs(totals: Totals): Inputs {
  return Object.fromEntries(
    Object.entries(totals).map(([key, value]) => [key, String(value)]),
  );
}

function display(totals: Totals, { key, rate }: (typeof categories)[number]) {
  const value = totals[key];
  if (value === undefined) return "Unavailable";
  const rounded = value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  return rate
    ? `${rounded}/${totals[`${key}_attempts`]?.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
    : rounded;
}

export default function MatchupBaselinePanel({
  managedId,
  snapshotId,
  from,
  through,
  dropId,
  availableOn,
  yahooOpponentId,
  onUse,
}: {
  managedId: string;
  snapshotId: string;
  from: string;
  through: string;
  dropId: string;
  availableOn?: string;
  yahooOpponentId?: string | null;
  onUse: (estimates: [Inputs, Inputs]) => void;
}) {
  const [page, setPage] = useState<Baseline | null>(null);
  const [opponentId, setOpponentId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const selected = page?.opponents.find(
    ({ id }) => id === (yahooOpponentId ?? opponentId),
  );

  async function read(id = "") {
    setBusy(true);
    setError("");
    if (page) setPage({ ...page, own: null, opponent: null });
    const params = new URLSearchParams({ snapshot_id: snapshotId });
    if (id) {
      params.set("opponent_id", id);
      params.set("date_from", from);
      params.set("date_to", through);
      if (dropId) params.set("drop_id", dropId);
      if (dropId && availableOn) params.set("available_on", availableOn);
    }
    try {
      setPage(
        await profileRequest<Baseline>(
          `/managed-teams/${managedId}/matchup-baseline?${params}`,
        ),
      );
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Could not estimate remaining production.",
      );
    } finally {
      setBusy(false);
    }
  }

  const own = page?.own;
  const opponent = page?.opponent;
  return (
    <section
      className="explanation"
      aria-label="Remaining production estimator"
    >
      <h4>Estimate remaining production</h4>
      <p className="fine-print">
        Estimates give current starters priority. Today's starts require
        verified tipoff times and lineup rules.
      </p>
      {!page && (
        <button
          className="button"
          type="button"
          disabled={busy}
          onClick={() => void read()}
        >
          {yahooOpponentId
            ? "Load saved Yahoo opponent"
            : "Load league opponents"}
        </button>
      )}
      {page && (
        <div className="research-filters">
          {yahooOpponentId ? (
            <p>
              {selected?.roster_available
                ? `Matched Yahoo opponent · ${selected.name}`
                : "Sync the league to load the Yahoo opponent's roster."}
            </p>
          ) : (
            <label>
              Opponent roster
              <select
                value={opponentId}
                disabled={busy}
                onChange={(event) => {
                  setOpponentId(event.target.value);
                  setPage({ ...page, own: null, opponent: null, checks: [] });
                  setError("");
                }}
              >
                <option value="">Choose opponent</option>
                {page.opponents.map((team) => (
                  <option
                    value={team.id}
                    key={team.id}
                    disabled={!team.roster_available}
                  >
                    {team.name}
                    {team.roster_available ? "" : " · No saved roster"}
                  </option>
                ))}
              </select>
            </label>
          )}
          {yahooOpponentId === null && (
            <p>
              Choose the scoreboard opponent's roster or sync and reload the
              scoreboard.
            </p>
          )}
          <button
            className="button"
            type="button"
            disabled={
              busy ||
              !selected?.roster_available ||
              !from ||
              !through ||
              from > through
            }
            onClick={() => {
              if (selected?.roster_available) void read(selected.id);
            }}
          >
            Preview remaining totals
          </button>
        </div>
      )}
      {busy && <p role="status">Estimating both rosters…</p>}
      {error && <p role="alert">{error}</p>}
      {Boolean(page?.checks.length) && (
        <ul>
          {page?.checks.map((check) => (
            <li key={check.key}>{check.detail}</li>
          ))}
        </ul>
      )}
      {page && own && opponent && (
        <>
          <p className="fine-print">
            Scheduled dates {page.from_date} through {page.through_date}.
            {page.sample_from &&
              ` Game-log sample ${page.sample_from} through ${page.sample_through}.`}
            {dropId &&
              ` The selected drop fills open slots after teammates from ${availableOn || page.from_date} onward.`}
          </p>
          <div className="table-scroll">
            <table className="research-table">
              <caption>Estimated remaining totals</caption>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">
                    {own.name} · {own.starts} starts
                  </th>
                  <th scope="col">
                    {opponent.name} · {opponent.starts} starts
                  </th>
                </tr>
              </thead>
              <tbody>
                {categories.map((category) => (
                  <tr key={category.key}>
                    <th scope="row">{category.label}</th>
                    <td>{display(own.totals, category)}</td>
                    <td>{display(opponent.totals, category)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button
            type="button"
            className="button"
            disabled={
              !Object.keys(own.totals).length &&
              !Object.keys(opponent.totals).length
            }
            onClick={() => onUse([inputs(own.totals), inputs(opponent.totals)])}
          >
            Use estimated totals
          </button>
        </>
      )}
    </section>
  );
}
