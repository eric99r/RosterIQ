import { useState } from "react";
import { readCategoryPriorities } from "./categoryPriorities";
import { profileRequest } from "./profileApi";
import { SlotMoves, type SlotMove } from "./ReplacementRankings";
import { platformName, type Platform } from "./teamSelection";

const providerLinks: Record<Platform, string> = {
  yahoo: "https://basketball.fantasysports.yahoo.com/",
  espn: "https://fantasy.espn.com/basketball/",
  sleeper: "https://sleeper.com/",
};

interface TradeSide {
  sends: string;
  receives: string;
  sends_games: number;
  receives_games: number;
  slot_moves: SlotMove[];
  improved: string[];
  worsened: string[];
  categories: {
    key: string;
    unit: "per_game" | "percent";
    before: number | null;
    after: number | null;
    direction: "higher" | "lower" | null;
    before_players: number;
    after_players: number;
  }[];
}

const coverageLabels = {
  ready: "Roster identified",
  partial: "Some players unresolved",
  unavailable: "Roster unavailable",
};

interface TradePage {
  status: "ready" | "needs_snapshot" | "no_games";
  partners: {
    team_id: string;
    name: string;
    coverage: keyof typeof coverageLabels;
    players: number;
    resolved: number;
  }[];
  priorities: string[];
  partner_priorities: string[];
  partner_priority_source: "below_median" | "all_categories" | null;
  from_date: string | null;
  through_date: string | null;
  blocked: number;
  incomplete: number;
  one_sided: number;
  total: number;
  items: { manager: TradeSide; partner: TradeSide }[];
}

function format(value: number | null, percent: boolean, contributors: number) {
  return value === null
    ? "Unavailable"
    : `${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}${percent ? "%" : ""} (${contributors})`;
}

function effect({ before, after, direction }: TradeSide["categories"][number]) {
  if (before === null || after === null || direction === null) return "Unknown";
  if (Math.abs(before - after) < 1e-9) return "Even";
  const improved = direction === "higher" ? after > before : after < before;
  return improved ? "Improves" : "Worsens";
}

function TeamImpact({ heading, side }: { heading: string; side: TradeSide }) {
  return (
    <section aria-label={heading}>
      <h4>{heading}</h4>
      <p>
        Receives <strong>{side.receives}</strong> · {side.receives_games}{" "}
        observed games
        <br />
        Sends {side.sends} · {side.sends_games} observed games
      </p>
      <p>Priority gains {side.improved.join(", ")}</p>
      {side.worsened.length > 0 && (
        <p>Priority concessions {side.worsened.join(", ")}</p>
      )}
      <div className="table-scroll">
        <table className="research-table">
          <caption>Roster production before and after</caption>
          <thead>
            <tr>
              <th scope="col">Category</th>
              <th scope="col">Before</th>
              <th scope="col">After</th>
              <th scope="col">Effect</th>
            </tr>
          </thead>
          <tbody>
            {side.categories.map((row) => (
              <tr key={row.key}>
                <th scope="row">{row.key}</th>
                <td>
                  {format(
                    row.before,
                    row.unit === "percent",
                    row.before_players,
                  )}
                </td>
                <td>
                  {format(row.after, row.unit === "percent", row.after_players)}
                </td>
                <td>{effect(row)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SlotMoves moves={side.slot_moves} />
    </section>
  );
}

export default function TradeSuggestions({
  managedId,
  snapshotId,
  platform,
  categoryKeys,
}: {
  managedId: string;
  snapshotId: string;
  platform: Platform;
  categoryKeys: string[];
}) {
  const [page, setPage] = useState<TradePage | null>(null);
  const [partnerId, setPartnerId] = useState("");
  const [checkedPartner, setCheckedPartner] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const selected = page?.partners.find((team) => team.team_id === partnerId);
  const result = Boolean(partnerId && partnerId === checkedPartner);

  async function load(id = "") {
    setBusy(true);
    setError("");
    setCheckedPartner("");
    const params = new URLSearchParams({ snapshot_id: snapshotId });
    if (id) params.set("partner_id", id);
    for (const key of readCategoryPriorities(managedId)) {
      if (categoryKeys.includes(key)) params.append("priority", key);
    }
    try {
      const data = await profileRequest<TradePage>(
        `/managed-teams/${managedId}/trade-suggestions?${params}`,
      );
      setPage(data);
      setCheckedPartner(id);
      if (!id) setPartnerId("");
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Trade research is unavailable.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="catalog team-roster" aria-label="NBA trade suggestions">
      <div className="section-heading">
        <h2>NBA trade suggestions</h2>
      </div>
      <p className="fine-print">
        Compare one-for-one trades by roster fit and category impact. Your saved
        category priorities guide your side. Other teams’ priorities are
        estimated.
      </p>
      {!page && (
        <button
          type="button"
          className="button"
          disabled={busy}
          onClick={() => void load()}
        >
          Find trade partners
        </button>
      )}
      {page?.status === "needs_snapshot" && (
        <p>Sync a fresh league-wide roster snapshot to evaluate offers.</p>
      )}
      {page && page.partners.length === 0 && (
        <p>No other teams are available in this saved league.</p>
      )}
      {page && page.partners.length > 0 && (
        <div className="research-filters">
          <label>
            Trade partner
            <select
              value={partnerId}
              disabled={busy}
              onChange={(event) => {
                setPartnerId(event.target.value);
                setCheckedPartner("");
                setError("");
              }}
            >
              <option value="">Choose a team</option>
              {page.partners.map((team) => (
                <option value={team.team_id} key={team.team_id}>
                  {team.name} · {coverageLabels[team.coverage]}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="button"
            disabled={busy || !selected || selected.coverage === "unavailable"}
            onClick={() => void load(partnerId)}
          >
            Find one-for-one trades
          </button>
        </div>
      )}
      {selected && (
        <p className="fine-print">
          {selected.resolved} of {selected.players} active and bench players
          identified for {selected.name}.
        </p>
      )}
      {busy && <p role="status">Checking trade fit…</p>}
      {error && <p role="alert">{error}</p>}
      {result && page && selected && (
        <>
          {page.status === "no_games" ? (
            <p>Recent game logs are unavailable for trade research.</p>
          ) : (
            <>
              {page.from_date && (
                <p className="fine-print">
                  Observed games from {page.from_date} through{" "}
                  {page.through_date}. Counts are per player per game.
                  Percentages use shooting volume. The number in parentheses is
                  players with evidence.
                </p>
              )}
              <p>Your priorities {page.priorities.join(", ")}</p>
              {page.partner_priority_source === "below_median" ? (
                <p>
                  Estimated partner needs {page.partner_priorities.join(", ")}
                </p>
              ) : (
                <p>
                  Evaluating all categories for {selected.name}. A below-median
                  priority set was unavailable.
                </p>
              )}
              {page.items.length ? (
                <p>
                  Showing {page.items.length} of {page.total} complementary
                  trades.
                </p>
              ) : (
                <p>
                  No trade with verified slot fit improved more priority
                  categories than it gave up on both sides.
                </p>
              )}
              {(page.blocked > 0 ||
                page.incomplete > 0 ||
                page.one_sided > 0) && (
                <p className="fine-print">
                  {page.blocked} failed slot checks · {page.incomplete} lacked
                  evidence · {page.one_sided} lacked a benefit for both teams
                </p>
              )}
              {page.items.map(({ manager, partner }, index) => (
                <details className="explanation" key={index}>
                  <summary>
                    Send {manager.sends} for {manager.receives}
                  </summary>
                  <div className="settings-review">
                    <TeamImpact heading="Your roster" side={manager} />
                    <TeamImpact heading={selected.name} side={partner} />
                  </div>
                  <a
                    className="button"
                    href={providerLinks[platform]}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    Open {platformName[platform]} Fantasy
                  </a>
                  <p className="fine-print">
                    Check the current trade deadline and approval rules in the
                    fantasy app.
                  </p>
                </details>
              ))}
            </>
          )}
        </>
      )}
    </section>
  );
}
