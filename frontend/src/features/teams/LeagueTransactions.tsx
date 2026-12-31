import { useState } from "react";
import { profileRequest } from "./profileApi";
import { platformName } from "./teamSelection";

type Provider = "espn" | "sleeper" | "yahoo";

interface PlayerMove {
  provider_player_id: string;
  name: string | null;
}

interface Transaction {
  transaction_id: string;
  kind: "free_agent" | "waiver" | "trade" | "lineup" | "other";
  status: "complete" | "failed" | "pending" | "canceled" | "unknown";
  event_label?: string | null;
  created_at: string | null;
  updated_at: string | null;
  waiver_bid: number | null;
  adds: PlayerMove[];
  drops: PlayerMove[];
  lineup_moves?: (PlayerMove & {
    from_slot: string | null;
    to_slot: string | null;
  })[];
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
  week: number | null;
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
  lineup: "Lineup",
  other: "Other move",
};
const statuses = {
  complete: "Complete",
  failed: "Failed",
  pending: "Pending",
  canceled: "Canceled",
  unknown: "Unknown",
};
const direction = { received: "To roster", sent: "From roster" };
const formatTime = (value: string) => new Date(value).toLocaleString();

const playerLabel = (player: PlayerMove, provider: Provider) =>
  player.name || `${platformName[provider]} ID ${player.provider_player_id}`;

function PlayerMoves({
  players,
  provider,
}: {
  players: PlayerMove[];
  provider: Provider;
}) {
  return players.length ? (
    <ul>
      {players.map((player) => (
        <li key={player.provider_player_id}>{playerLabel(player, provider)}</li>
      ))}
    </ul>
  ) : (
    "—"
  );
}

function HistoryTable({
  page,
  provider,
}: {
  page: HistoryPage;
  provider: Provider;
}) {
  return (
    <div className="table-scroll">
      <table className="research-table transaction-history-table">
        <caption>Observed {platformName[provider]} transactions</caption>
        <thead>
          <tr>
            <th scope="col">Move</th>
            <th scope="col">Status</th>
            <th scope="col">Add</th>
            <th scope="col">Drop</th>
            {provider === "espn" && <th scope="col">Lineup changes</th>}
            <th scope="col">
              {provider === "sleeper" ? "Picks and budget" : "Waiver bid"}
            </th>
            <th scope="col">Provider time</th>
          </tr>
        </thead>
        <tbody>
          {page.items.map((row) => {
            const timestamp = row.updated_at ?? row.created_at;
            return (
              <tr key={row.transaction_id}>
                <th scope="row">{row.event_label ?? kinds[row.kind]}</th>
                <td>
                  {provider === "espn" && row.status === "complete"
                    ? "Executed"
                    : statuses[row.status]}
                </td>
                <td>
                  <PlayerMoves players={row.adds} provider={provider} />
                </td>
                <td>
                  <PlayerMoves players={row.drops} provider={provider} />
                </td>
                {provider === "espn" && (
                  <td>
                    {row.lineup_moves?.length ? (
                      <ul>
                        {row.lineup_moves.map((move, index) => (
                          <li key={`${move.provider_player_id}-${index}`}>
                            {playerLabel(move, provider)} ·{" "}
                            {move.from_slot ?? "Unknown slot"} →{" "}
                            {move.to_slot ?? "Unknown slot"}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      "—"
                    )}
                  </td>
                )}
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

export default function LeagueTransactions({
  managedId,
  provider,
}: {
  managedId: string;
  provider: Provider;
}) {
  const label = platformName[provider];
  const weekly = provider !== "yahoo";
  const [week, setWeek] = useState("");
  const [page, setPage] = useState<HistoryPage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load(offset: number) {
    setBusy(true);
    setPage(null);
    setError("");
    try {
      const query = weekly
        ? `?${new URLSearchParams({ week, offset: String(offset) })}`
        : "";
      setPage(
        await profileRequest<HistoryPage>(
          `/${provider}/managed-teams/${managedId}/transactions${query}`,
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : `${label} transactions are unavailable.`,
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="catalog team-roster"
      aria-label={`${label} transaction history`}
    >
      <div className="section-heading">
        <h2>{label} transaction history</h2>
      </div>
      <p className="fine-print">
        {weekly
          ? `Moves reported by ${label} for this roster and week.`
          : "Recent completed adds, drops, and trades reported by Yahoo for this roster and season."}
      </p>
      <div className="research-filters">
        {weekly && (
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
        )}
        <button
          className="button"
          type="button"
          disabled={(weekly && !week) || busy}
          onClick={() => void load(0)}
        >
          Load transactions
        </button>
      </div>
      {busy && <p role="status">Reading {label} transactions…</p>}
      {error && <p role="alert">{error}</p>}
      {page && (
        <>
          <p className="fine-print">
            {page.season} · {page.week !== null && `Week ${page.week} · `}
            {page.total} transactions · Checked {formatTime(page.observed_at)}
          </p>
          {page.items.length ? (
            <HistoryTable page={page} provider={provider} />
          ) : (
            <p>
              {label} returned no transactions for this roster and{" "}
              {weekly ? "week" : "season"}.
            </p>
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
