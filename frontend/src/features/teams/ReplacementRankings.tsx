import type { Check } from "./handoff/manualPlans";
import type { Production } from "./matchup/model";

export interface SlotMove {
  player: string;
  from_slot: string | null;
  to_slot: string;
}

export interface Rankings {
  provider_status: string;
  observed_at: string | null;
  next_offset: number | null;
  priorities: string[];
  outgoing_games: number;
  items: {
    asset_id: string;
    name: string;
    availability: "available" | "waivers";
    rank: number | null;
    games: number;
    from_date: string | null;
    through_date: string | null;
    improved: string[];
    worsened: string[];
    unknown: string[];
    checks: Check[];
    slot_moves: SlotMove[];
    categories: {
      key: string;
      stat?: string | null;
      added_rate?: Production | null;
      dropped_rate?: Production | null;
      unit: "total" | "percent";
      change: number | null;
      roster_change: number | null;
    }[];
  }[];
}

export function SlotMoves({ moves }: { moves: SlotMove[] }) {
  return moves.length > 0 ? (
    <ul>
      {moves.map((move) => (
        <li key={`${move.player}-${move.from_slot}-${move.to_slot}`}>
          {move.from_slot
            ? `Move ${move.player} from ${move.from_slot} to ${move.to_slot}`
            : `Place ${move.player} at ${move.to_slot}`}
        </li>
      ))}
    </ul>
  ) : null;
}

export default function ReplacementRankings({
  result,
  onChoose,
}: {
  result: Rankings;
  onChoose: (id: string) => void;
}) {
  return (
    <section className="explanation" aria-label="NBA replacement rankings">
      <h3>NBA replacement rankings</h3>
      {result.provider_status !== "checked" ? (
        <p>
          Could not verify availability. Check the provider connection and sync
          the roster.
        </p>
      ) : (
        <>
          <p>
            Priorities {result.priorities.join(", ")} · {result.outgoing_games}{" "}
            games for the player you would drop
          </p>
          <p className="fine-print">
            Uses observed games and ranks this provider page by priority
            categories improved minus those worsened. Edit your priorities in
            NBA category strategy.
          </p>
          {result.observed_at && (
            <p className="fine-print">
              Availability checked{" "}
              {new Date(result.observed_at).toLocaleString()}
            </p>
          )}
          {!result.items.length && <p>No verified candidates on this page.</p>}
          {result.items.map((item) => (
            <details className="explanation" key={item.asset_id}>
              <summary>
                {item.rank === null ? "Unranked" : `#${item.rank}`} ·{" "}
                {item.name} ·{" "}
                {item.availability === "available" ? "Free agent" : "Waivers"} ·{" "}
                {item.improved.length} improved, {item.worsened.length} worsened
              </summary>
              <p>
                {item.games} observed games
                {item.from_date &&
                  ` · ${item.from_date} through ${item.through_date}`}
              </p>
              {item.improved.length > 0 && (
                <p>Improves {item.improved.join(", ")}</p>
              )}
              {item.worsened.length > 0 && (
                <p>Worsens {item.worsened.join(", ")}</p>
              )}
              {item.unknown.length > 0 && (
                <p>Missing evidence for {item.unknown.join(", ")}</p>
              )}
              <ul>
                {item.categories.map((category) => {
                  const percent = category.unit === "percent";
                  const change = percent
                    ? category.roster_change
                    : category.change;
                  return (
                    <li key={category.key}>
                      {category.key}{" "}
                      {change === null
                        ? "unavailable"
                        : `${change > 0 ? "+" : ""}${change.toLocaleString(
                            undefined,
                            {
                              maximumFractionDigits: 2,
                            },
                          )} ${percent ? "percentage points" : "per game"}`}
                    </li>
                  );
                })}
              </ul>
              <SlotMoves moves={item.slot_moves} />
              <ul>
                {item.checks
                  .filter((check) => check.state !== "verified")
                  .map((check) => (
                    <li key={check.key}>{check.detail}</li>
                  ))}
              </ul>
              <button
                className="button"
                type="button"
                onClick={() => onChoose(item.asset_id)}
              >
                Select {item.name} for comparison
              </button>
            </details>
          ))}
        </>
      )}
    </section>
  );
}
