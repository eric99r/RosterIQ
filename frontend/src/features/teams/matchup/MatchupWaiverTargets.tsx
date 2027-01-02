import { useState } from "react";
import type { Settings } from "../teamSelection";
import { leagueCategoryStat } from "./leagueCategoryStat";
import { evaluateMatchup, type Matchup } from "./model";

export interface WaiverTargeting {
  leagueCategories: NonNullable<Settings["settings"]["categories"]>;
  rank: (priorities: string[]) => void;
}

export default function MatchupWaiverTargets({
  matchup,
  targeting,
}: {
  matchup: Matchup;
  targeting: WaiverTargeting;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  if (matchup.yahoo?.final_result) return null;

  const targets = evaluateMatchup(matchup, undefined).flatMap((row) => {
    if (
      (row.keep !== "loss" && row.keep !== "tie") ||
      row.baseline === null ||
      row.projectedOpponent === null
    )
      return [];
    const direction = row.category.key === "turnovers" ? "lower" : "higher";
    const leagueCategory = targeting.leagueCategories.find(
      ({ key, direction: rule }) =>
        rule === direction && leagueCategoryStat(key) === row.category.key,
    );
    const gap = Math.abs(row.baseline - row.projectedOpponent);
    return leagueCategory ? [{ key: leagueCategory.key, row, gap }] : [];
  });
  const priorities = targets
    .map(({ key }) => key)
    .filter((key) => selected.includes(key));
  if (!targets.length) return null;

  return (
    <fieldset className="settings-priorities">
      <legend>Find pickups for this matchup</legend>
      <p className="fine-print">
        Pick categories where your keep-roster estimate trails or ties. The
        waiver board ranks historical fit. Use the planner to check usable
        starts for this week.
      </p>
      <div>
        {targets.map(({ key, row, gap }) => {
          const checked = priorities.includes(key);
          return (
            <label key={key}>
              <input
                type="checkbox"
                checked={checked}
                onChange={() =>
                  setSelected(
                    checked
                      ? priorities.filter((priority) => priority !== key)
                      : [...priorities, key],
                  )
                }
              />
              {row.category.label} ·{" "}
              {row.keep === "tie"
                ? "Tied"
                : `Trail by ${gap.toLocaleString(undefined, { maximumFractionDigits: 2 })}${row.category.rate ? " pp" : ""}`}
            </label>
          );
        })}
      </div>
      <button
        type="button"
        className="button primary"
        disabled={!priorities.length}
        onClick={() => targeting.rank(priorities)}
      >
        Rank pickups for this matchup
      </button>
    </fieldset>
  );
}
