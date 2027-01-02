import { useImperativeHandle, useRef, useState, type Ref } from "react";
import { SelectedMovePreview } from "./AddDropComparison";
import { readCategoryPriorities } from "./categoryPriorities";
import type { Check } from "./handoff/manualPlans";
import type { Pickup, WaiverScenario } from "./matchup/model";
import { profileRequest } from "./profileApi";
import { SlotMoves, type SlotMove } from "./ReplacementRankings";

const messages = {
  needs_snapshot: "Sync a fresh, league-wide roster to rank pickups.",
  unavailable:
    "Could not verify availability. Check the provider connection and try again.",
  unsupported: "This provider does not report available players.",
  no_games: "Not enough recent games for the rostered players.",
};

interface Board {
  status: "checked" | keyof typeof messages;
  observed_at: string | null;
  next_offset: number | null;
  from_date: string;
  through_date: string;
  candidates: number;
  needs: string[];
  priorities: string[];
  priority_source: "saved" | "below_median" | "all_categories";
  items: {
    add_id: string;
    drop_id: string;
    add_name: string;
    drop_name: string;
    availability: "available" | "waivers";
    positions: string[];
    add_games: number;
    drop_games: number;
    improved: string[];
    worsened: string[];
    unknown: string[];
    checks: Check[];
    slot_moves: SlotMove[];
    categories: Pickup["categories"];
  }[];
}

const labels = {
  saved: "Saved priorities",
  below_median: "Team needs",
  all_categories: "All league categories",
};
const names = (keys: string[]) =>
  keys.map((key) => key.replace(/^yahoo:\d+ \((.+)\)$/, "$1")).join(" · ");

interface Context {
  managedId: string;
  snapshotId: string;
  onPlan: (scenario: WaiverScenario) => void;
}

function Picks({
  board,
  offset,
  managedId,
  snapshotId,
  onPlan,
  source,
}: Context & {
  board: Board;
  offset: number;
  source?: "matchup";
}) {
  const [filter, setFilter] = useState("all");
  const [all, setAll] = useState(false);
  const matches = board.items.filter(
    (item) => filter === "all" || item.availability === filter,
  );
  return (
    <>
      <div className="waiver-summary">
        <div>
          <span>
            {source === "matchup"
              ? "Matchup targets"
              : labels[board.priority_source]}
          </span>
          <strong>{names(board.priorities)}</strong>
        </div>
        {board.priority_source !== "below_median" && (
          <div>
            <span>Weaker than the rival median</span>
            <strong>{names(board.needs) || "No confirmed gaps"}</strong>
          </div>
        )}
        <div>
          <span>Positive swaps</span>
          <strong>
            {board.items.length} of {board.candidates} candidates
          </strong>
        </div>
      </div>
      <p className="waiver-note">
        Games from {board.from_date} through {board.through_date}
        {board.observed_at &&
          ` · Availability checked ${new Date(board.observed_at).toLocaleString()}`}
      </p>
      <details className="waiver-method">
        <summary>How pickups are ranked</summary>
        <p>
          One best swap per pickup on this provider page. Each focus category
          gained counts +1 and each lost counts −1. Only positive swaps with a
          verified slot appear. Team needs break ties.
        </p>
        <p>
          Set pickup priorities in NBA category strategy and refresh this board.
          Without priorities, we target categories where your team trails the
          median of at least three opponents. If no gaps are clear, we use all
          categories.
        </p>
        <p>
          Players need three regular-season games in the 30-day window. Counts
          use per-game averages. Shooting uses the roster's combined makes and
          attempts. Check scoring rules and acquisition limits in your league.
          The preview rechecks availability without changing your team. Model
          two swaps to compare them across your saved matchups.
        </p>
      </details>
      {board.items.length > 0 && (
        <div
          className="team-actions"
          role="group"
          aria-label="Pickup availability"
        >
          {(
            [
              ["all", "All"],
              ["available", "Free agents"],
              ["waivers", "Waivers"],
            ] as const
          ).map(([key, label]) => (
            <button
              className="button"
              key={key}
              aria-pressed={filter === key}
              onClick={() => {
                setFilter(key);
                setAll(false);
              }}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {!matches.length && (
        <p role="status">
          {!board.candidates
            ? "No matched free agents or waiver candidates on this page."
            : board.items.length
              ? "No ranked pickups match this filter."
              : "No positive swaps with enough data and verified roster fit on this page."}
        </p>
      )}
      {matches.slice(0, all ? undefined : 5).map((item) => {
        const gains = item.improved.filter((key) =>
          board.priorities.includes(key),
        );
        const losses = item.worsened.filter((key) =>
          board.priorities.includes(key),
        );
        return (
          <details key={item.add_id} className="waiver-pick">
            <summary>
              <span
                className="waiver-score"
                aria-label={`Net focus gain ${gains.length - losses.length}`}
              >
                +{gains.length - losses.length}
              </span>
              <span>
                <strong>{item.add_name}</strong>
                <small>
                  {item.positions.join("/")} ·{" "}
                  {item.availability === "available" ? "Free agent" : "Waivers"}
                </small>
              </span>
              <span>
                Drop {item.drop_name}
                <small>
                  Gains {names(gains)}
                  {losses.length > 0 && ` · Loses ${names(losses)}`}
                </small>
              </span>
              <span className="waiver-review">Review</span>
            </summary>
            <div className="waiver-detail">
              <p>
                {item.add_name} · {item.add_games} games / {item.drop_name} ·{" "}
                {item.drop_games} games
              </p>
              <p>Improves {names(item.improved)}</p>
              {!!item.worsened.length && <p>Worsens {names(item.worsened)}</p>}
              {!!item.unknown.length && <p>Unknown {names(item.unknown)}</p>}
              <SlotMoves moves={item.slot_moves} />
              {item.checks
                .filter((check) => check.state === "review")
                .map((check) => (
                  <p key={check.key}>{check.detail}</p>
                ))}
              <button
                className="button primary"
                type="button"
                onClick={() =>
                  onPlan({
                    pickup: {
                      asset_id: item.add_id,
                      name: item.add_name,
                      availability: item.availability,
                      categories: item.categories,
                    },
                    dropId: item.drop_id,
                    dropName: item.drop_name,
                    offset,
                    from: board.from_date,
                    through: board.through_date,
                    targetCategories:
                      source === "matchup" ? board.priorities : undefined,
                  })
                }
              >
                Model swap in matchup planner
              </button>
              <SelectedMovePreview
                managedId={managedId}
                snapshotId={snapshotId}
                offset={offset}
                from={board.from_date}
                through={board.through_date}
                boardFocus={board.priorities}
                pickups={[{ id: item.add_id, name: item.add_name }]}
                roster={[{ id: item.drop_id, name: item.drop_name }]}
              />
            </div>
          </details>
        );
      })}
      {matches.length > 5 && (
        <button className="button" onClick={() => setAll(!all)}>
          {all ? "Show top five" : `Show all ${matches.length} pickups`}
        </button>
      )}
    </>
  );
}

export interface WaiverBoardHandle {
  rank: (priorities: string[], source?: "matchup") => void;
}

export default function WaiverBoard({
  managedId,
  snapshotId,
  categoryKeys,
  ready,
  onPlan,
  ref,
}: Context & {
  categoryKeys: string[];
  ready: boolean;
  ref?: Ref<WaiverBoardHandle>;
}) {
  const [board, setBoard] = useState<Board>();
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [request, setRequest] = useState<{
    priorities: string[];
    source?: "matchup";
  }>({ priorities: [] });
  const boardSection = useRef<HTMLElement>(null);
  const loading = useRef(false);

  async function load(next: number, priorities: string[], source?: "matchup") {
    if (loading.current) return;
    loading.current = true;
    setRequest({ priorities, source });
    setBusy(true);
    setBoard(undefined);
    setError("");
    const params = new URLSearchParams({
      snapshot_id: snapshotId,
      availability_offset: String(next),
    });
    for (const key of priorities) {
      if (categoryKeys.includes(key)) params.append("priority", key);
    }
    try {
      const result = await profileRequest<Board>(
        `/managed-teams/${managedId}/waiver-board?${params}`,
      );
      setBoard(result);
      setOffset(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rank pickups.");
    } finally {
      loading.current = false;
      setBusy(false);
    }
  }
  useImperativeHandle(ref, () => ({
    rank(priorities, source) {
      boardSection.current?.focus({ preventScroll: true });
      boardSection.current?.scrollIntoView({ block: "start" });
      if (ready) void load(0, priorities, source);
    },
  }));
  return (
    <section
      className="catalog team-roster waiver-board"
      aria-label="NBA waiver wire"
      ref={boardSection}
      tabIndex={-1}
    >
      <div className="section-heading">
        <div>
          <h2>NBA waiver wire</h2>
          <p className="waiver-note">
            {ready
              ? "Find free agents and waiver claims that help your categories."
              : messages.needs_snapshot}
          </p>
        </div>
        {ready && (
          <div className="team-actions">
            <button
              className="button primary"
              disabled={busy}
              onClick={() => {
                if (request.source)
                  void load(0, request.priorities, request.source);
                else void load(0, readCategoryPriorities(managedId));
              }}
            >
              {busy
                ? "Ranking…"
                : request.source
                  ? "Refresh matchup targets"
                  : board
                    ? "Refresh pickups"
                    : "Rank pickups"}
            </button>
            {request.source && (
              <button
                type="button"
                className="button"
                disabled={busy}
                onClick={() => void load(0, readCategoryPriorities(managedId))}
              >
                Rank from team strategy
              </button>
            )}
          </div>
        )}
      </div>
      {busy && <p role="status">Checking availability and roster fit…</p>}
      {error && <p role="alert">{error}</p>}
      {ready &&
        board &&
        (board.status !== "checked" ? (
          <p role="status">{messages[board.status]}</p>
        ) : (
          <>
            <Picks
              board={board}
              offset={offset}
              managedId={managedId}
              snapshotId={snapshotId}
              onPlan={onPlan}
              source={request.source}
            />
            {(offset > 0 || board.next_offset !== null) && (
              <div className="pagination">
                <button
                  className="button"
                  disabled={!offset}
                  onClick={() =>
                    void load(offset - 25, request.priorities, request.source)
                  }
                >
                  Previous
                </button>
                <span>Provider page {offset / 25 + 1}</span>
                <button
                  className="button"
                  disabled={board.next_offset === null}
                  onClick={() =>
                    void load(
                      board.next_offset ?? 0,
                      request.priorities,
                      request.source,
                    )
                  }
                >
                  Next
                </button>
              </div>
            )}
          </>
        ))}
    </section>
  );
}
