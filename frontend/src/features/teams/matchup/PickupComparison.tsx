import { useState } from "react";
import { leagueCategoryStat } from "./leagueCategoryStat";
import {
  categories,
  comparePickups,
  confirmedStarts,
  withFewerPickupStarts,
  type Matchup,
  type Pickup,
} from "./model";

function startsLabel(matchup: Matchup, pickup: Pickup) {
  const starts = confirmedStarts(matchup, pickup);
  return starts
    ? `${starts.addStarts} added · ${starts.dropStarts} lost`
    : "Confirm usable starts";
}

export default function PickupComparison({
  matchups,
  first,
  second,
  firstDrop,
  secondDrop,
  onSwitch,
  onOpenStarts,
  targetCategories = [],
}: {
  matchups: Matchup[];
  first: Pickup;
  second: Pickup;
  firstDrop?: string;
  secondDrop?: string;
  onSwitch?: () => void;
  onOpenStarts: (index: number, side: "first" | "second") => void;
  targetCategories?: string[];
}) {
  const [targeted, setTargeted] = useState(false);
  const [missedBy, setMissedBy] = useState("");
  const missedPickup = [first, second].find(
    ({ asset_id }) => asset_id === missedBy,
  );
  const targetStats = new Set(targetCategories.map(leagueCategoryStat));
  const targets = categories.filter(({ key }) => targetStats.has(key));
  const focus =
    targeted && targets.length
      ? new Set(targets.map(({ key }) => key))
      : undefined;
  const scopeSize = focus?.size ?? categories.length;
  const rows = matchups.map((matchup) => {
    const confirmed = comparePickups(matchup, first, second, focus);
    const scenario =
      missedPickup && withFewerPickupStarts(matchup, missedPickup, 1);
    return {
      matchup,
      ...confirmed,
      scenario: scenario
        ? comparePickups(scenario, first, second, confirmed.sharedStats)
        : null,
    };
  });
  const current = rows[0];
  const future = rows
    .slice(1)
    .filter(
      ({ matchup, shared }) => shared && matchup.start > current.matchup.end,
    )
    .sort((a, b) => a.matchup.start.localeCompare(b.matchup.start));
  const overlaps = future.some(
    ({ matchup }, index) =>
      index > 0 && matchup.start <= future[index - 1].matchup.end,
  );
  const futureDifference = future.reduce((sum, row) => sum + row.difference, 0);

  function label(pickup: Pickup, drop: string | undefined) {
    return first.name === second.name && drop
      ? `${pickup.name} with ${drop} dropped`
      : pickup.name;
  }

  function edge(difference: number) {
    if (!difference) return "Even";
    const winner =
      difference > 0 ? label(first, firstDrop) : label(second, secondDrop);
    return `${winner} by ${Math.abs(difference)}`;
  }

  function startsButton(
    matchup: Matchup,
    index: number,
    side: "first" | "second",
  ) {
    const item = side === "first" ? first : second;
    const name = label(item, side === "first" ? firstDrop : secondDrop);
    const week = matchup.label || `Matchup ${index + 1}`;
    return (
      <button
        type="button"
        className="button"
        aria-label={`Edit ${name} starts for ${week}`}
        onClick={() => onOpenStarts(index, side)}
      >
        {startsLabel(matchup, item)}
      </button>
    );
  }

  return (
    <section aria-label="Pickup comparison across matchups">
      {targets.length > 0 && (
        <div
          className="team-actions"
          role="group"
          aria-label="Categories to compare"
        >
          <button
            type="button"
            className={focus ? "button" : "button primary"}
            aria-pressed={!focus}
            onClick={() => setTargeted(false)}
          >
            All categories
          </button>
          <button
            type="button"
            className={focus ? "button primary" : "button"}
            aria-pressed={!!focus}
            onClick={() => setTargeted(true)}
          >
            Waiver targets
          </button>
        </div>
      )}
      {focus && (
        <p className="fine-print">
          Comparing both swaps on {targets.map(({ label }) => label).join(", ")}
          .
        </p>
      )}
      <p className="fine-print">
        Use the same keep-roster totals for both pickups and confirm each
        pickup's starts for each matchup. The comparison uses categories
        resolved for both pickups and counts a category win as one point and a
        tie as half.
      </p>
      {current.shared > 0 && (
        <p>Current matchup edge · {edge(current.difference)}</p>
      )}
      {current.matchup.end && future.length > 0 && !overlaps && (
        <p>
          Upcoming matchup edge · {edge(futureDifference)} across{" "}
          {future.length} of {rows.length - 1} saved upcoming matchups
        </p>
      )}
      {current.matchup.end && overlaps && (
        <p>Use non-overlapping dates to combine upcoming matchups.</p>
      )}
      {onSwitch && (
        <button type="button" className="button" onClick={onSwitch}>
          Edit starts for {label(second, secondDrop)}
        </button>
      )}
      <label className="field">
        Test one fewer start
        <select
          value={missedPickup?.asset_id ?? ""}
          onChange={(event) => setMissedBy(event.target.value)}
        >
          <option value="">Use confirmed starts</option>
          <option value={first.asset_id}>{label(first, firstDrop)}</option>
          <option value={second.asset_id}>{label(second, secondDrop)}</option>
        </select>
      </label>
      {missedPickup && (
        <p className="fine-print">
          The scenario removes one confirmed start from this pickup in each
          week. The other swap and both drop estimates keep their confirmed
          starts.
        </p>
      )}
      <div className="table-scroll">
        <table className="research-table">
          <caption>Projected pickup comparison</caption>
          <thead>
            <tr>
              <th scope="col">Matchup</th>
              <th scope="col">
                {first.name}
                {firstDrop && <div>Drop {firstDrop}</div>}
              </th>
              <th scope="col">
                {second.name}
                {secondDrop && <div>Drop {secondDrop}</div>}
              </th>
              <th scope="col">Category points edge</th>
              {missedPickup && <th scope="col">Edge with one fewer start</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map(
              (
                {
                  matchup,
                  firstEdges,
                  secondEdges,
                  shared,
                  difference,
                  scenario,
                },
                index,
              ) => (
                <tr key={index}>
                  <th scope="row">{matchup.label || `Matchup ${index + 1}`}</th>
                  <td>
                    {startsButton(matchup, index, "first")}
                    {firstEdges.length > 0 && (
                      <div>Edge in {firstEdges.join(", ")}</div>
                    )}
                  </td>
                  <td>
                    {startsButton(matchup, index, "second")}
                    {secondEdges.length > 0 && (
                      <div>Edge in {secondEdges.join(", ")}</div>
                    )}
                  </td>
                  <td>
                    {shared
                      ? `${edge(difference)} · ${shared}/${scopeSize} categories`
                      : "Needs shared category estimates"}
                  </td>
                  {missedPickup && (
                    <td>
                      {!scenario
                        ? "No confirmed start to remove"
                        : scenario.shared
                          ? `${edge(scenario.difference)} · ${scenario.shared}/${scopeSize} categories`
                          : "Needs shared category estimates"}
                    </td>
                  )}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
