import { useRef, useState } from "react";
import {
  categories,
  confirmedStarts,
  confirmedStarts,
  emptyStarts,
  evaluateMatchup,
  manualPickup,
  newMatchup,
  record,
  zeroTotals,
  type Inputs,
  type Matchup,
  type Pickup,
  type ScoreMode,
  type WaiverScenario,
} from "./model";
import YahooScoreboardImport from "./YahooScoreboardImport";
import YahooLineupPanel from "./YahooLineupPanel";
import StartEstimatePanel from "./StartEstimatePanel";
import MatchupBaselinePanel from "./MatchupBaselinePanel";
import PickupComparison from "./PickupComparison";
import StartSensitivity from "./StartSensitivity";
import { leagueCategoryStat } from "./leagueCategoryStat";
import MatchupWaiverTargets, {
  type WaiverTargeting,
} from "./MatchupWaiverTargets";

interface Plan {
  mode: ScoreMode;
  matchups: Matchup[];
  manualName: string;
  manualRates: [Inputs, Inputs];
}

function readPlan(key: string): Plan {
  try {
    const plan = JSON.parse(localStorage.getItem(key) ?? "null");
    if (
      (plan?.mode === "categories" || plan?.mode === "one_win") &&
      Array.isArray(plan.matchups) &&
      plan.matchups.length > 0 &&
      plan.matchups.every(
        (item: Matchup) =>
          typeof item?.label === "string" &&
          typeof item.start === "string" &&
          typeof item.end === "string" &&
          item.score?.length === 2 &&
          item.remaining?.length === 2 &&
          item.starts,
      )
    ) {
      return {
        ...plan,
        manualName: typeof plan.manualName === "string" ? plan.manualName : "",
        manualRates:
          plan.manualRates?.length === 2 ? plan.manualRates : [{}, {}],
      };
    }
  } catch {
    // Fall back to a blank local matchup.
  }
  return {
    mode: "categories",
    matchups: [newMatchup("Current matchup")],
    manualName: "",
    manualRates: [{}, {}],
  };
}

function StatInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value?: string;
  onChange: (value: string) => void;
}) {
  return (
    <input
      aria-label={label}
      type="number"
      min="0"
      step="any"
      value={value ?? ""}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function StatGrid({
  values,
  onChange,
  prefix,
  sides = ["Your team", "Opponent"],
}: {
  values: [Inputs, Inputs];
  onChange: (values: [Inputs, Inputs]) => void;
  prefix: string;
  sides?: [string, string];
}) {
  return (
    <table className="research-table matchup-inputs">
      <thead>
        <tr>
          <th scope="col">Category</th>
          <th scope="col">{sides[0]}</th>
          <th scope="col">{sides[1]}</th>
        </tr>
      </thead>
      <tbody>
        {categories.map(({ key, label, rate }) => (
          <tr key={key}>
            <th scope="row">{label}</th>
            {values.map((input, side) => {
              const who = sides[side].toLowerCase();
              const change = (field: keyof Inputs, value: string) => {
                const next: [Inputs, Inputs] = [values[0], values[1]];
                next[side] = { ...input, [field]: value };
                onChange(next);
              };
              return (
                <td key={who}>
                  <div className="matchup-values">
                    <label>
                      {rate && <span>Makes</span>}
                      <StatInput
                        label={`${prefix} ${who} ${label}${rate ? " makes" : ""}`}
                        value={input[key]}
                        onChange={(value) => change(key, value)}
                      />
                    </label>
                    {rate && (
                      <label>
                        <span>Attempts</span>
                        <StatInput
                          label={`${prefix} ${who} ${label} attempts`}
                          value={input[`${key}_attempts`]}
                          onChange={(value) => change(`${key}_attempts`, value)}
                        />
                      </label>
                    )}
                  </div>
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function format(value: number | null, percentage: boolean) {
  return value === null
    ? "—"
    : value.toLocaleString(undefined, { maximumFractionDigits: 2 }) +
        (percentage ? "%" : "");
}

const outcomeLabel = {
  win: "Lead",
  loss: "Trail",
  tie: "Tied",
  unknown: "Unknown",
};

function Results({
  matchup,
  pickup,
  mode,
  targetCategories,
}: {
  matchup: Matchup;
  pickup: Pickup | undefined;
  mode: ScoreMode;
  targetCategories?: string[];
}) {
  const results = evaluateMatchup(matchup, pickup);
  const targetStats = new Set(targetCategories?.map(leagueCategoryStat));
  const targets = results.filter(({ category }) =>
    targetStats.has(category.key),
  );
  const starts = confirmedStarts(matchup, pickup);
  const current = record(results.map((row) => row.current));
  const baseline = record(results.map((row) => row.keep));
  const replacement = record(results.map((row) => row.swap));
  function line(count: typeof current) {
    return `${count.win}–${count.loss}–${count.tie}${count.unknown ? ` · ${count.unknown} unknown` : ""}`;
  }
  function summary(count: typeof current) {
    if (mode === "categories" || count.unknown) return line(count);
    const result =
      count.win === count.loss
        ? "Tie"
        : count.win > count.loss
          ? "Win"
          : "Loss";
    return `${result} · ${line(count)} categories`;
  }
  return (
    <>
      <p>
        Current scoreboard {line(current)} · Keep estimate {summary(baseline)}
        {pickup && ` · Swap estimate ${summary(replacement)}`}
      </p>
      {matchup.yahoo?.final_result && (
        <p>Yahoo final result {matchup.yahoo.final_result}</p>
      )}
      {targets.length > 0 && (
        <section className="roster-fit" aria-label="Waiver target outcomes">
          <strong>Waiver target outcomes</strong>
          <ul>
            {targets.map(({ category, keep, swap, baseline, withPickup }) => (
              <li key={category.key}>
                <strong>{category.label}</strong> · {outcomeLabel[keep]} (
                {format(baseline, category.rate)}) →{" "}
                {starts
                  ? `${outcomeLabel[swap]} (${format(withPickup, category.rate)})`
                  : "Confirm usable starts"}
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="table-scroll">
        <table className="research-table matchup-results">
          <caption>Category margins and estimated outcomes</caption>
          <thead>
            <tr>
              <th scope="col">Category</th>
              <th scope="col">Now</th>
              <th scope="col">Keep roster</th>
              <th scope="col">Opponent estimate</th>
              {pickup && <th scope="col">With pickup</th>}
            </tr>
          </thead>
          <tbody>
            {results.map(
              ({
                category,
                mine,
                theirs,
                current,
                baseline,
                projectedOpponent,
                withPickup,
                keep,
                swap,
              }) => {
                const margin =
                  mine === null || theirs === null ? null : mine - theirs;
                const impact =
                  keep !== "unknown" && swap !== "unknown" && keep !== swap
                    ? swap === "win" || keep === "loss"
                      ? "Could swing"
                      : "Lead at risk"
                    : "";
                return (
                  <tr key={category.key}>
                    <th scope="row">{category.label}</th>
                    <td>
                      {format(mine, category.rate)} vs{" "}
                      {format(theirs, category.rate)}
                      {margin !== null && (
                        <small>
                          {outcomeLabel[current]} · Gap{" "}
                          {format(Math.abs(margin), false)}
                          {category.rate ? " pp" : ""}
                        </small>
                      )}
                    </td>
                    <td>
                      {format(baseline, category.rate)}
                      <small>{outcomeLabel[keep]}</small>
                    </td>
                    <td>{format(projectedOpponent, category.rate)}</td>
                    {pickup && (
                      <td>
                        {format(withPickup, category.rate)}
                        <small>
                          {outcomeLabel[swap]}
                          {impact ? ` · ${impact}` : ""}
                        </small>
                      </td>
                    )}
                  </tr>
                );
              },
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function MatchupPlanner({
  managedId,
  pickups,
  dropId: rankedDropId,
  snapshotId,
  availabilityOffset: rankedOffset = 0,
  yahoo = false,
  waiverScenarios = [],
  onClearWaivers,
  waiverSaveError = false,
  waiverTargeting,
}: {
  managedId: string;
  pickups: Pickup[];
  dropId: string;
  snapshotId?: string;
  availabilityOffset?: number;
  yahoo?: boolean;
  waiverScenarios?: WaiverScenario[];
  onClearWaivers?: () => void;
  waiverSaveError?: boolean;
  waiverTargeting?: WaiverTargeting;
}) {
  const [waiverScenario, previousWaiver] = waiverScenarios;
  const storageKey = `rosteriq.nbaMatchups.v1.${managedId}`;
  const [plan, setPlan] = useState(() => readPlan(storageKey));
  const [index, setIndex] = useState(0);
  const [selection, setSelection] = useState<{
    id: string;
    scenario?: WaiverScenario;
  }>({ id: "" });
  const candidate =
    selection.scenario === waiverScenario
      ? selection.id
      : waiverScenario
        ? "waiver"
        : "";
  const waiver =
    candidate === "waiver"
      ? waiverScenario
      : candidate === "previous-waiver"
        ? previousWaiver
        : undefined;
  const comparedWaiver =
    waiver === undefined
      ? undefined
      : waiver === waiverScenario
        ? previousWaiver
        : waiverScenario;
  const dropId = waiver?.dropId ?? rankedDropId;
  const baselineDropId = waiver ? "" : dropId;
  const availabilityOffset = waiver?.offset ?? rankedOffset;
  const pickupStartsInput = useRef<HTMLInputElement>(null);
  const matchupStartInput = useRef<HTMLInputElement>(null);
  const matchupEndInput = useRef<HTMLInputElement>(null);
  function setCandidate(id: string) {
    setSelection({ id, scenario: waiverScenario });
  }
  const [alternative, setAlternative] = useState("");
  const [saveError, setSaveError] = useState(false);
  const matchup = plan.matchups[index];
  const chosen =
    waiver?.pickup ?? pickups.find((pickup) => pickup.asset_id === candidate);
  const alternatives = waiver
    ? []
    : pickups.filter((item) => item.asset_id !== chosen?.asset_id);
  const other = alternatives.find((item) => item.asset_id === alternative);
  const scopedPickup = (item: Pickup, outgoingId: string) => ({
    ...item,
    asset_id: `${snapshotId ?? ""}/${outgoingId}/${item.asset_id}`,
  });
  const pickup =
    candidate === "manual"
      ? manualPickup(plan.manualName, plan.manualRates)
      : chosen
        ? scopedPickup(chosen, dropId)
        : undefined;
  const comparison = comparedWaiver
    ? scopedPickup(comparedWaiver.pickup, comparedWaiver.dropId)
    : chosen && other && dropId
      ? scopedPickup(other, dropId)
      : undefined;
  const starts = pickup
    ? (matchup.starts[pickup.asset_id] ?? emptyStarts)
    : emptyStarts;
  const baselineDate = baselineDropId ? starts.effectiveOn : undefined;
  const opponentKey =
    matchup.yahooOpponentId === null
      ? "unmatched"
      : (matchup.yahooOpponentId ?? "manual");

  function openStarts(week: number, side: "first" | "second" = "first") {
    if (side === "second") {
      if (comparedWaiver) {
        setCandidate(waiver === waiverScenario ? "previous-waiver" : "waiver");
      } else if (other && chosen) {
        setCandidate(other.asset_id);
        setAlternative(chosen.asset_id);
      }
    }
    setIndex(week);
    const { start, end } = plan.matchups[week];
    if (!start || (end && start > end)) matchupStartInput.current?.focus();
    else if (!end) matchupEndInput.current?.focus();
    else pickupStartsInput.current?.focus();
  }

  function save(next: Plan) {
    setPlan(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      setSaveError(false);
    } catch {
      setSaveError(true);
    }
  }

  function update(changes: Partial<Matchup>) {
    const datesChanged =
      changes.start !== undefined || changes.end !== undefined;
    save({
      ...plan,
      matchups: plan.matchups.map((item, i) =>
        i === index
          ? {
              ...item,
              ...(datesChanged
                ? { starts: {}, yahooOpponentId: undefined }
                : {}),
              ...(datesChanged || changes.score ? { yahoo: undefined } : {}),
              ...changes,
            }
          : item,
      ),
    });
  }

  function addMatchup() {
    setIndex(plan.matchups.length);
    save({
      ...plan,
      matchups: [
        ...plan.matchups,
        newMatchup(`Upcoming matchup ${plan.matchups.length}`),
      ],
    });
  }

  function editManual(
    changes: Partial<Pick<Plan, "manualName" | "manualRates">>,
  ) {
    const matchups = plan.matchups.map((item) => {
      const starts = { ...item.starts };
      delete starts.manual;
      return { ...item, starts };
    });
    save({ ...plan, matchups, ...changes });
  }

  return (
    <section
      id="nba-matchup-planner"
      tabIndex={-1}
      className="explanation matchup-planner"
      aria-label="NBA matchup planner"
    >
      <h3>NBA matchup planner</h3>
      <p className="fine-print">
        Standard nine categories. Enter your scoreboard, then estimate remaining
        production to compare pickup options.
      </p>
      {yahoo && (
        <YahooScoreboardImport
          key={index}
          managedId={managedId}
          matchups={plan.matchups}
          selectedIndex={index}
          onOpen={setIndex}
          onApply={(mode, imported, append) => {
            if (append) setIndex(plan.matchups.length);
            save({
              ...plan,
              mode: append ? plan.mode : mode,
              matchups: append
                ? [...plan.matchups, imported]
                : plan.matchups.map((item, i) =>
                    i === index ? imported : item,
                  ),
            });
          }}
        />
      )}
      {matchup.yahoo && (
        <p className="fine-print">
          Yahoo Week {matchup.yahoo.week} · Checked{" "}
          {new Date(matchup.yahoo.observed_at).toLocaleString()}. Shooting
          categories need makes and attempts for estimates.
        </p>
      )}
      {waiverSaveError && (
        <p role="alert">This browser could not update saved waiver swaps.</p>
      )}
      {waiverScenario && onClearWaivers && (
        <div className="team-actions">
          <button className="button" type="button" onClick={onClearWaivers}>
            Clear saved waiver swaps
          </button>
        </div>
      )}
      <div className="research-filters">
        <label>
          Matchup
          <select
            value={index}
            onChange={(event) => setIndex(Number(event.target.value))}
          >
            {plan.matchups.map((item, i) => (
              <option value={i} key={i}>
                {item.label || `Matchup ${i + 1}`}
              </option>
            ))}
          </select>
        </label>
        <button className="button" type="button" onClick={addMatchup}>
          Add upcoming matchup
        </button>
        <label>
          Scoring
          <select
            value={plan.mode}
            onChange={(event) =>
              save({ ...plan, mode: event.target.value as ScoreMode })
            }
          >
            <option value="categories">Head-to-head categories</option>
            <option value="one_win">Head-to-head one win</option>
          </select>
        </label>
        <label>
          Opponent or matchup name
          <input
            value={matchup.label}
            maxLength={80}
            onChange={(event) => update({ label: event.target.value })}
          />
        </label>
        <label>
          Matchup start
          <input
            ref={matchupStartInput}
            type="date"
            value={matchup.start}
            max={matchup.end || undefined}
            onChange={(event) => update({ start: event.target.value })}
          />
        </label>
        <label>
          Matchup end
          <input
            ref={matchupEndInput}
            type="date"
            value={matchup.end}
            min={matchup.start || undefined}
            onChange={(event) => update({ end: event.target.value })}
          />
        </label>
      </div>
      {saveError && (
        <p role="alert">This browser could not save your matchup inputs.</p>
      )}
      {matchup.start && matchup.end && matchup.start > matchup.end && (
        <p role="alert">Matchup start must be on or before the end.</p>
      )}
      <details>
        <summary>Enter current scoreboard</summary>
        <p className="fine-print">
          For FG% and FT%, enter makes then attempts. Use zero only for a known
          zero.
        </p>
        <button
          type="button"
          className="button"
          onClick={() => update({ score: [zeroTotals(), zeroTotals()] })}
        >
          Start both scores at zero
        </button>
        <StatGrid
          values={matchup.score}
          onChange={(score) => update({ score })}
          prefix="Current"
        />
      </details>
      <details>
        <summary>Enter remaining production estimates</summary>
        {snapshotId && (
          <MatchupBaselinePanel
            key={`${index}/${matchup.start}/${matchup.end}/${baselineDropId}/${baselineDate ?? ""}/${opponentKey}`}
            managedId={managedId}
            snapshotId={snapshotId}
            from={matchup.start}
            through={matchup.end}
            dropId={baselineDropId}
            availableOn={baselineDate}
            yahooOpponentId={matchup.yahooOpponentId}
            onUse={(estimates) =>
              update({
                remaining: [
                  { ...matchup.remaining[0], ...estimates[0] },
                  { ...matchup.remaining[1], ...estimates[1] },
                ],
                starts: Object.fromEntries(
                  Object.entries(matchup.starts).map(([id, value]) => [
                    id,
                    { ...value, verified: false },
                  ]),
                ),
              })
            }
          />
        )}
        <p className="fine-print">
          Enter the totals you expect from remaining starts. Include the
          outgoing player in your team estimate.
        </p>
        <StatGrid
          values={matchup.remaining}
          onChange={(remaining) => update({ remaining })}
          prefix="Remaining"
        />
      </details>
      {pickups.length === 0 && !waiverScenario && (
        <p className="fine-print">
          Enter a manual swap or rank NBA replacements above to use observed
          player rates.
        </p>
      )}
      <div className="research-filters">
        <label>
          Pickup to model
          <select
            value={
              candidate === "manual" || waiver
                ? candidate
                : (chosen?.asset_id ?? "")
            }
            onChange={(event) => setCandidate(event.target.value)}
          >
            <option value="">Keep current roster</option>
            <option value="manual">Manual add/drop</option>
            {waiverScenario && (
              <option value="waiver">
                Add {waiverScenario.pickup.name} / Drop{" "}
                {waiverScenario.dropName}
              </option>
            )}
            {previousWaiver && (
              <option value="previous-waiver">
                Add {previousWaiver.pickup.name} / Drop{" "}
                {previousWaiver.dropName}
              </option>
            )}
            {pickups.map((item) => (
              <option key={item.asset_id} value={item.asset_id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        {pickup && (
          <>
            <label>
              Usable starts for pickup
              <input
                ref={pickupStartsInput}
                type="number"
                min="0"
                step="1"
                value={starts.added}
                onChange={(event) =>
                  update({
                    starts: {
                      ...matchup.starts,
                      [pickup.asset_id]: {
                        ...starts,
                        added: event.target.value,
                        verified: false,
                      },
                    },
                  })
                }
              />
            </label>
            <label>
              Usable starts lost with drop
              <input
                type="number"
                min="0"
                step="1"
                value={starts.dropped}
                onChange={(event) =>
                  update({
                    starts: {
                      ...matchup.starts,
                      [pickup.asset_id]: {
                        ...starts,
                        dropped: event.target.value,
                        verified: false,
                      },
                    },
                  })
                }
              />
            </label>
            <label>
              <input
                type="checkbox"
                checked={starts.verified}
                onChange={(event) =>
                  update({
                    starts: {
                      ...matchup.starts,
                      [pickup.asset_id]: {
                        ...starts,
                        verified: event.target.checked,
                      },
                    },
                  })
                }
              />
              I checked eligible slots, remaining games, locks,{" "}
              {pickup.availability !== "available" ? "waiver timing, " : ""}and
              add limits
            </label>
          </>
        )}
      </div>
      {pickup?.availability === "manual" && (
        <details>
          <summary>Enter player estimates per game</summary>
          <label>
            Swap name
            <input
              value={plan.manualName}
              maxLength={80}
              onChange={(event) =>
                editManual({ manualName: event.target.value })
              }
            />
          </label>
          <p className="fine-print">
            Use average makes and attempts per played game for shooting
            categories.
          </p>
          <StatGrid
            values={plan.manualRates}
            onChange={(manualRates) => editManual({ manualRates })}
            prefix="Per game"
            sides={["Pickup", "Drop"]}
          />
        </details>
      )}
      {pickup && (
        <p className="fine-print">
          Set the matchup dates and confirm usable starts for each player.
          Estimates use{" "}
          {pickup.availability === "manual" ? "your entered" : "observed"}{" "}
          per-game production and assume the pickup goes through.
        </p>
      )}
      {yahoo && (
        <YahooLineupPanel
          key={`${index}/${matchup.start}/${matchup.end}`}
          managedId={managedId}
          from={matchup.start}
          through={matchup.end}
        />
      )}
      {waiver && (
        <p className="fine-print">
          Waiver wire rates from {waiver.from} through {waiver.through}. Confirm
          usable starts for each matchup to compare the swap with keeping your
          roster. Check current availability before making a move.
        </p>
      )}
      {pickup && chosen && snapshotId && dropId && (
        <StartEstimatePanel
          key={`${index}/${dropId}/${chosen.asset_id}/${matchup.start}/${matchup.end}/${availabilityOffset}`}
          managedId={managedId}
          snapshotId={snapshotId}
          addId={chosen.asset_id}
          dropId={dropId}
          from={matchup.start}
          through={matchup.end}
          offset={availabilityOffset}
          waivers={chosen.availability === "waivers"}
          onUse={(added, dropped, effectiveOn) =>
            update({
              starts: {
                ...matchup.starts,
                [pickup.asset_id]: {
                  added: String(added),
                  dropped: String(dropped),
                  verified: false,
                  effectiveOn,
                },
              },
            })
          }
        />
      )}
      <Results
        matchup={matchup}
        pickup={pickup}
        mode={plan.mode}
        targetCategories={waiver?.targetCategories}
      />
      {waiverTargeting && (
        <MatchupWaiverTargets
          key={`${index}/${matchup.start}/${matchup.end}`}
          matchup={matchup}
          targeting={waiverTargeting}
        />
      )}
      {pickup && (
        <StartSensitivity
          key={`${index}/${pickup.asset_id}`}
          matchup={matchup}
          pickup={pickup}
        />
      )}
      {chosen && dropId && alternatives.length > 0 && (
        <div className="research-filters">
          <label>
            Compare with another pickup
            <select
              value={other?.asset_id ?? ""}
              onChange={(event) => setAlternative(event.target.value)}
            >
              <option value="">Choose a pickup</option>
              {alternatives.map((item) => (
                <option key={item.asset_id} value={item.asset_id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          {comparison && (
            <button
              className="button"
              type="button"
              onClick={() => {
                setCandidate(alternative);
                setAlternative(chosen.asset_id);
              }}
            >
              Model {comparison.name} instead
            </button>
          )}
        </div>
      )}
      {pickup && comparison && (
        <PickupComparison
          matchups={plan.matchups}
          first={pickup}
          second={comparison}
          firstDrop={waiver?.dropName}
          secondDrop={comparedWaiver?.dropName}
          targetCategories={[
            ...(waiver?.targetCategories ?? []),
            ...(comparedWaiver?.targetCategories ?? []),
          ]}
          onOpenStarts={openStarts}
          onSwitch={
            comparedWaiver ? () => openStarts(index, "second") : undefined
          }
        />
      )}
      {pickup && !comparison && plan.matchups.length > 1 && (
        <div className="table-scroll">
          <table className="research-table">
            <caption>Same pickup across saved matchups</caption>
            <thead>
              <tr>
                <th scope="col">Matchup</th>
                <th scope="col">Keep</th>
                <th scope="col">Swap</th>
              </tr>
            </thead>
            <tbody>
              {plan.matchups.map((item, i) => {
                const rows = evaluateMatchup(item, pickup);
                const keep = record(rows.map((row) => row.keep));
                const swap = record(rows.map((row) => row.swap));
                const format = (count: typeof keep) =>
                  `${count.win}–${count.loss}–${count.tie}${count.unknown ? ` · ${count.unknown} unknown` : ""}`;
                return (
                  <tr key={i}>
                    <th scope="row">{item.label}</th>
                    <td>{format(keep)}</td>
                    <td>
                      {format(swap)}{" "}
                      <button
                        type="button"
                        className="button"
                        aria-label={`Edit ${pickup.name || "pickup"} starts for ${item.label || `Matchup ${i + 1}`}`}
                        onClick={() => openStarts(i)}
                      >
                        {confirmedStarts(item, pickup)
                          ? "Edit starts"
                          : "Confirm usable starts"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="fine-print">
        Unknown inputs leave categories unresolved. Apply your league’s
        tiebreaker in the fantasy app.
      </p>
    </section>
  );
}
