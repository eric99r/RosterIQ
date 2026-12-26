import { useState } from "react";
import { profileRequest } from "./profileApi";

interface PlayerMove {
  provider_player_id: string;
  name: string | null;
}

interface Transaction {
  transaction_id: string;
  kind: "free_agent" | "waiver" | "trade" | "other";
  status: "complete" | "failed" | "pending" | "unknown";
  created_at: string | null;
  updated_at: string | null;
  waiver_bid: number | null;
  adds: PlayerMove[];
  drops: PlayerMove[];
  draft_picks: {
    direction: "received" | "sent";
    season: number;
    round: number;
    original_roster: number;
  }[];
  budget_transfers: { direction: "received" | "sent"; amount: number }[];
}

interface HistoryPage {
  season: number;
  week: number;
  observed_at: string;
  items: Transaction[];
  total: number;
  offset: number;
  next_offset: number | null;
}

const kinds = {
  free_agent: "Free agent",
  waiver: "Waiver",
  trade: "Trade",
  other: "Other move",
};
const statuses = {
  complete: "Complete",
  failed: "Failed",
  pending: "Pending",
  unknown: "Unknown",
};
const direction = { received: "To roster", sent: "From roster" };
const formatTime = (value: string) => new Date(value).toLocaleString();

function PlayerMoves({ players }: { players: PlayerMove[] }) {
  return players.length ? (
    <ul>
      {players.map((player) => (
        <li key={player.provider_player_id}>
          {player.name || `Sleeper ID ${player.provider_player_id}`}
        </li>
      ))}
    </ul>
  ) : (
    "—"
  );
}

function HistoryTable({ page }: { page: HistoryPage }) {
  return (
    <div className="table-scroll">
      <table className="research-table sleeper-transaction-table">
        <caption>Observed Sleeper transactions</caption>
        <thead>
          <tr>
            <th scope="col">Move</th>
            <th scope="col">Status</th>
            <th scope="col">Add</th>
            <th scope="col">Drop</th>
            <th scope="col">Picks and budget</th>
            <th scope="col">Provider time</th>
          </tr>
        </thead>
        <tbody>
          {page.items.map((row) => {
            const timestamp = row.updated_at ?? row.created_at;
            return (
              <tr key={row.transaction_id}>
                <th scope="row">{kinds[row.kind]}</th>
                <td>{statuses[row.status]}</td>
                <td>
                  <PlayerMoves players={row.adds} />
                </td>
                <td>
                  <PlayerMoves players={row.drops} />
                </td>
                <td>
                  {row.draft_picks.length ||
                  row.budget_transfers.length ||
                  row.waiver_bid !== null ? (
                    <ul>
                      {row.waiver_bid !== null && (
                        <li>Bid {row.waiver_bid} FAAB</li>
                      )}
                      {row.draft_picks.map((pick, index) => (
                        <li key={`pick-${index}`}>
                          {direction[pick.direction]} {pick.season} round{" "}
                          {pick.round} · original roster {pick.original_roster}
                        </li>
                      ))}
                      {row.budget_transfers.map((move, index) => (
                        <li key={`budget-${index}`}>
                          {direction[move.direction]} {move.amount} FAAB
                        </li>
                      ))}
                    </ul>
                  ) : (
                    "—"
                  )}
                </td>
                <td>{timestamp ? formatTime(timestamp) : "Unknown"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function SleeperTransactions({
  managedId,
}: {
  managedId: string;
}) {
  const [week, setWeek] = useState("");
  const [page, setPage] = useState<HistoryPage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load(offset: number) {
    setBusy(true);
    setPage(null);
    setError("");
    try {
      const params = new URLSearchParams({ week, offset: String(offset) });
      setPage(
        await profileRequest<HistoryPage>(
          `/sleeper/managed-teams/${managedId}/transactions?${params}`,
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Sleeper transactions are unavailable.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="catalog team-roster"
      aria-label="Sleeper transaction history"
    >
      <div className="section-heading">
        <h2>Sleeper transaction history</h2>
      </div>
      <p className="fine-print">
        Moves reported by Sleeper for this roster and week.
      </p>
      <div className="research-filters">
        <label>
          Transaction week
          <select
            value={week}
            disabled={busy}
            onChange={(event) => {
              setWeek(event.target.value);
              setPage(null);
              setError("");
            }}
          >
            <option value="">Choose a week</option>
            {Array.from({ length: 18 }, (_, index) => index + 1).map(
              (value) => (
                <option value={value} key={value}>
                  Week {value}
                </option>
              ),
            )}
          </select>
        </label>
        <button
          className="button"
          type="button"
          disabled={!week || busy}
          onClick={() => void load(0)}
        >
          Load transactions
        </button>
      </div>
      {busy && <p role="status">Reading Sleeper transactions…</p>}
      {error && <p role="alert">{error}</p>}
      {page && (
        <>
          <p className="fine-print">
            {page.season} · Week {page.week} · {page.total} transactions ·
            Checked {formatTime(page.observed_at)}
          </p>
          {page.items.length ? (
            <HistoryTable page={page} />
          ) : (
            <p>Sleeper returned no transactions for this roster and week.</p>
          )}
          {(page.offset > 0 || page.next_offset !== null) && (
            <div className="team-actions">
              <button
                className="button"
                type="button"
                disabled={page.offset === 0}
                onClick={() => void load(Math.max(0, page.offset - 25))}
              >
                Previous transactions
              </button>
              <button
                className="button"
                type="button"
                disabled={page.next_offset === null}
                onClick={() => void load(page.next_offset ?? 0)}
              >
                Next transactions
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
