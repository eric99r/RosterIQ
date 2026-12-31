import { useState } from "react";
import {
  confirmedStarts,
  evaluateMatchup,
  record,
  type Matchup,
  type Pickup,
} from "./model";

const outcomes = { win: "Lead", loss: "Trail", tie: "Tied" };

export default function StartSensitivity({
  matchup,
  pickup,
}: {
  matchup: Matchup;
  pickup: Pickup;
}) {
  const [startsLost, setStartsLost] = useState(1);
  const starts = confirmedStarts(matchup, pickup);
  if (!starts || starts.addStarts === 0) return null;

  const scenarioStarts =
    starts.addStarts - Math.min(startsLost, starts.addStarts);
  const confirmed = evaluateMatchup(matchup, pickup);
  const revised = evaluateMatchup(
    {
      ...matchup,
      starts: {
        ...matchup.starts,
        [pickup.asset_id]: {
          ...matchup.starts[pickup.asset_id],
          added: String(scenarioStarts),
        },
      },
    },
    pickup,
  );
  const shared = confirmed.flatMap(({ category, swap }, index) => {
    const next = revised[index].swap;
    return swap === "unknown" || next === "unknown"
      ? []
      : [{ label: category.label, before: swap, after: next }];
  });
  const changed = shared.filter(({ before, after }) => before !== after);
  const format = (counts: ReturnType<typeof record>) =>
    `${counts.win}–${counts.loss}–${counts.tie}`;

  return (
    <details className="explanation">
      <summary>What if the pickup starts fewer games?</summary>
      <p className="fine-print">
        Your confirmed plan uses {starts.addStarts} pickup starts. This estimate
        uses the same opponent totals and removes the same starts from the
        player you would drop.
      </p>
      <label className="field">
        Pickup starts in this scenario
        <input
          type="number"
          min={0}
          max={starts.addStarts - 1}
          step={1}
          value={scenarioStarts}
          onChange={(event) => {
            const count = event.target.valueAsNumber;
            if (!Number.isInteger(count)) return;
            setStartsLost(
              Math.max(1, Math.min(starts.addStarts, starts.addStarts - count)),
            );
          }}
        />
      </label>
      <div aria-live="polite">
        {shared.length ? (
          <>
            <p>
              Confirmed {format(record(shared.map(({ before }) => before)))} ·
              Fewer starts {format(record(shared.map(({ after }) => after)))} ·{" "}
              {shared.length}/9 comparable categories (wins–losses–ties)
            </p>
            {changed.length ? (
              <ul>
                {changed.map(({ label, before, after }) => (
                  <li key={label}>
                    {label} · {outcomes[before]} → {outcomes[after]}
                  </li>
                ))}
              </ul>
            ) : (
              <p>Category outcomes stay the same in this scenario.</p>
            )}
          </>
        ) : (
          <p>No category has enough data for both estimates.</p>
        )}
      </div>
    </details>
  );
}
