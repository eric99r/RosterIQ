import { useState } from "react";
import {
  categoryPriorityKey,
  readCategoryPriorities,
} from "./categoryPriorities";
import { profileRequest } from "./profileApi";
import type { Settings } from "./teamSelection";

const positionDetails = {
  PG: ["Point guard", "Check assists and steals against turnovers."],
  SG: ["Shooting guard", "Check threes and scoring, along with shot volume."],
  SF: ["Small forward", "Check threes, steals, and rebounds for balance."],
  PF: ["Power forward", "Check rebounds, blocks, and shooting volume."],
  C: ["Center", "Check rebounds, blocks, FG%, and the impact of free throws."],
} as const;
type Position = keyof typeof positionDetails;
const positions = Object.keys(positionDetails) as Position[];
const guidanceLabels = {
  strength: "Roster strength",
  competitive: "Near league middle",
  needs_support: "Needs support",
  insufficient: "Insufficient evidence",
};

interface Strategy {
  status: "needs_rosters" | "needs_games" | "analyzed";
  from_date: string | null;
  through_date: string | null;
  roster_players: number;
  players: {
    entry_id: string;
    games: number;
    categories: {
      key: string;
      unit: "total" | "percent";
      value: number | null;
      attempts: number | null;
    }[];
  }[];
  categories: {
    key: string;
    unit: "total" | "percent" | null;
    team_value: number | null;
    league_median: number | null;
    contributors: number;
    comparable_teams: number;
    guidance: keyof typeof guidanceLabels;
  }[];
}

interface Player {
  id: string;
  name: string;
  slot: string;
  slot_kind: string;
  eligible_positions: string[] | null;
}

function PositionDepth({
  entries,
  slots,
  analysis,
  priorities,
}: {
  entries: Player[];
  slots: Settings["settings"]["roster_slots"];
  analysis: Strategy | null;
  priorities: string[];
}) {
  const [position, setPosition] = useState<Position>("PG");
  const active = entries.filter((player) =>
    ["starter", "bench"].includes(player.slot_kind),
  );
  const eligible = (key: Position) =>
    active.filter((player) => player.eligible_positions?.includes(key));
  const players = eligible(position);
  const samples = new Map(
    analysis?.players?.map((entry) => [entry.entry_id, entry]),
  );
  const selectedSlots = slots
    ?.filter((slot) => slot.kind === "starter" && slot.slot === position)
    .reduce((sum, slot) => sum + slot.count, 0);
  const missing = active.filter(
    (player) =>
      !positions.some((key) => player.eligible_positions?.includes(key)),
  ).length;

  return (
    <section className="nba-strategy-depth" aria-label="NBA position depth">
      <h3>Position depth</h3>
      <div className="team-actions" role="group" aria-label="NBA positions">
        {positions.map((key) => (
          <button
            className="button"
            key={key}
            type="button"
            aria-pressed={position === key}
            onClick={() => setPosition(key)}
          >
            {key} <span>{eligible(key).length}</span>
          </button>
        ))}
      </div>
      <p>
        <strong>{positionDetails[position][0]}</strong>
        {" · "}
        {players.length} eligible
        {selectedSlots === undefined
          ? ""
          : ` · ${selectedSlots} dedicated slots`}
      </p>
      {players.length > 0 ? (
        <ul className="nba-strategy-players">
          {players.map((player) => {
            const sample = samples.get(player.id);
            const label = (
              <>
                {player.name} <span>{player.slot}</span>
              </>
            );
            return (
              <li key={player.id}>
                {sample ? (
                  <details>
                    <summary>{label}</summary>
                    <p className="fine-print">{sample.games} played games</p>
                    <dl>
                      {sample.categories
                        .filter(
                          ({ key }) =>
                            !priorities.length || priorities.includes(key),
                        )
                        .map((stat) => (
                          <div key={stat.key}>
                            <dt>{stat.key}</dt>
                            <dd>
                              {valueLabel(stat.value, stat.unit)}
                              {stat.attempts !== null
                                ? ` · ${stat.attempts} attempts`
                                : stat.value !== null
                                  ? " per game"
                                  : ""}
                            </dd>
                          </div>
                        ))}
                    </dl>
                  </details>
                ) : (
                  label
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p>No roster player has verified {position} eligibility.</p>
      )}
      <p className="fine-print">{positionDetails[position][1]}</p>
      <p className="fine-print">
        Multi-position players count in each eligible position. Injured slots
        are excluded.
        {missing > 0 &&
          ` ${missing} ${missing === 1 ? "player lacks" : "players lack"} specific position eligibility.`}
      </p>
    </section>
  );
}

function valueLabel(value: number | null, unit: string | null) {
  if (value === null) return "Unavailable";
  return (
    value.toLocaleString(undefined, { maximumFractionDigits: 2 }) +
    (unit === "percent" ? "%" : "")
  );
}

export default function NbaCategoryStrategy({
  managedId,
  snapshotId,
  categories,
  slots,
  entries,
  onRankPickups,
}: {
  managedId: string;
  snapshotId?: string;
  categories: NonNullable<Settings["settings"]["categories"]>;
  slots: Settings["settings"]["roster_slots"];
  entries: Player[];
  onRankPickups?: (priorities: string[]) => void;
}) {
  const [selected, setSelected] = useState(() =>
    readCategoryPriorities(managedId),
  );
  const [analysis, setAnalysis] = useState<Strategy | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [saveError, setSaveError] = useState("");
  const active = categories
    .filter(({ key }) => selected.includes(key))
    .map(({ key }) => key);
  const byCategory = new Map(
    analysis?.categories.map((category) => [category.key, category]),
  );
  const suggestions = (
    guidance: "strength" | "competitive" | "needs_support",
  ) =>
    analysis?.categories
      .filter((category) => category.guidance === guidance)
      .map(({ key }) => key) ?? [];
  const strengths = suggestions("strength");
  const competitive = suggestions("competitive");
  const needsSupport = suggestions("needs_support");

  async function analyze() {
    if (!snapshotId) return;
    setBusy(true);
    setLoadError("");
    setAnalysis(null);
    try {
      setAnalysis(
        await profileRequest<Strategy>(
          `/managed-teams/${managedId}/category-strategy?snapshot_id=${encodeURIComponent(snapshotId)}`,
        ),
      );
    } catch (error) {
      setLoadError(
        error instanceof Error
          ? error.message
          : "Could not analyze this roster.",
      );
    } finally {
      setBusy(false);
    }
  }

  function save(keys: string[]) {
    try {
      localStorage.setItem(
        categoryPriorityKey(managedId),
        JSON.stringify(keys),
      );
      setSelected(keys);
      setSaveError("");
    } catch {
      setSaveError("This browser could not save category priorities.");
    }
  }

  return (
    <section
      className="explanation team-settings nba-strategy"
      aria-label="NBA category strategy"
    >
      <h3>NBA category strategy</h3>
      <PositionDepth
        entries={entries}
        slots={slots}
        analysis={analysis}
        priorities={active}
      />
      <div className="nba-strategy-heading">
        <div>
          <h3>Pickup priorities</h3>
          <p className="fine-print">
            {active.length > 0
              ? `${active.length} selected for this team`
              : "Waiver rankings will use team needs if available"}
          </p>
        </div>
        {snapshotId && (
          <button
            className="button"
            type="button"
            disabled={busy}
            onClick={() => void analyze()}
          >
            {busy ? "Analyzing…" : "Analyze category fit"}
          </button>
        )}
      </div>
      {loadError && <p role="alert">{loadError}</p>}
      {analysis?.status === "needs_rosters" && (
        <p>Sync a fresh league-wide roster to compare teams.</p>
      )}
      {analysis?.status === "needs_games" && (
        <p>Recent NBA box scores are unavailable for this roster.</p>
      )}
      {analysis?.status === "analyzed" && (
        <p className="fine-print">
          Observed roster production from {analysis.from_date} through{" "}
          {analysis.through_date}. Counting stats are per player per game.
          Percentages use combined attempts.
        </p>
      )}
      <div className="team-actions">
        {strengths.length > 0 && (
          <button
            type="button"
            className="button"
            onClick={() => save(strengths)}
          >
            Use roster strengths
          </button>
        )}
        {competitive.length > 0 && (
          <button
            type="button"
            className="button"
            onClick={() => save(competitive)}
          >
            Use middle categories
          </button>
        )}
        {needsSupport.length > 0 && (
          <button
            type="button"
            className="button"
            onClick={() => save(needsSupport)}
          >
            Use categories needing support
          </button>
        )}
        {active.length < categories.length && (
          <button
            type="button"
            className="button"
            onClick={() => save(categories.map(({ key }) => key))}
          >
            Use all categories
          </button>
        )}
        {active.length > 0 && (
          <button type="button" className="button" onClick={() => save([])}>
            Clear priorities
          </button>
        )}
      </div>
      <fieldset className="nba-strategy-grid">
        <legend className="sr-only">Choose pickup categories</legend>
        {categories.map(({ key, direction }) => {
          const row = byCategory.get(key);
          const checked = active.includes(key);
          return (
            <label
              key={key}
              className={
                checked ? "nba-strategy-card is-selected" : "nba-strategy-card"
              }
            >
              <strong>
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() =>
                    save(
                      checked
                        ? active.filter((item) => item !== key)
                        : [...active, key],
                    )
                  }
                />{" "}
                {key}
              </strong>
              <span>
                {row
                  ? guidanceLabels[row.guidance]
                  : direction === "lower"
                    ? "Lower is better"
                    : direction === "higher"
                      ? "Higher is better"
                      : "Direction unknown"}
              </span>
              {row && (
                <small>
                  Your roster {valueLabel(row.team_value, row.unit)} · Median{" "}
                  {valueLabel(row.league_median, row.unit)}
                  <br />
                  {row.contributors}/{analysis?.roster_players} players ·{" "}
                  {row.comparable_teams} other teams
                </small>
              )}
            </label>
          );
        })}
      </fieldset>
      {onRankPickups && (
        <div className="team-actions">
          <button
            type="button"
            className="button primary"
            onClick={() => onRankPickups(active)}
          >
            Rank waiver pickups
          </button>
        </div>
      )}
      {saveError && <p role="alert">{saveError}</p>}
    </section>
  );
}
