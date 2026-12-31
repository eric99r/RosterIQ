import {
  comparePickups,
  confirmedStarts,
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
}: {
  matchups: Matchup[];
  first: Pickup;
  second: Pickup;
  firstDrop?: string;
  secondDrop?: string;
  onSwitch?: () => void;
}) {
  const rows = matchups.map((matchup) => ({
    matchup,
    ...comparePickups(matchup, first, second),
  }));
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

  return (
    <section aria-label="Pickup comparison across matchups">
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
            </tr>
          </thead>
          <tbody>
            {rows.map(
              (
                { matchup, firstEdges, secondEdges, shared, difference },
                index,
              ) => (
                <tr key={index}>
                  <th scope="row">{matchup.label || `Matchup ${index + 1}`}</th>
                  <td>
                    {startsLabel(matchup, first)}
                    {firstEdges.length > 0 && (
                      <div>Edge in {firstEdges.join(", ")}</div>
                    )}
                  </td>
                  <td>
                    {startsLabel(matchup, second)}
                    {secondEdges.length > 0 && (
                      <div>Edge in {secondEdges.join(", ")}</div>
                    )}
                  </td>
                  <td>
                    {shared
                      ? `${edge(difference)} · ${shared}/9 categories`
                      : "Needs shared category estimates"}
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
