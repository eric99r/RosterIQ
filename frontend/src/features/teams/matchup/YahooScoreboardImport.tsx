import { useState } from "react";
import { profileRequest } from "../profileApi";
import {
  zeroTotals,
  type Inputs,
  type Matchup,
  type ScoreMode,
  type YahooObservation,
} from "./model";

interface Team {
  name: string;
  totals: Partial<Record<keyof Inputs, number>>;
  reported_rates: YahooObservation["reported_rates"][number];
}

interface Scoreboard {
  week: number;
  mode: ScoreMode;
  status: "scheduled" | "in_progress" | "final" | "unknown" | "no_matchup";
  before_start?: boolean;
  starts_on: string | null;
  ends_on: string | null;
  own: Team | null;
  opponent: Team | null;
  opponent_team_id?: string | null;
  observed_at: string;
  category_results: YahooObservation["category_results"];
  final_result: YahooObservation["final_result"];
}

function inputs(totals: Team["totals"]): Inputs {
  return Object.fromEntries(
    Object.entries(totals).map(([key, value]) => [key, String(value)]),
  );
}

export default function YahooScoreboardImport({
  managedId,
  matchups,
  selectedIndex,
  onApply,
  onOpen,
}: {
  managedId: string;
  matchups: Matchup[];
  selectedIndex: number;
  onApply: (mode: ScoreMode, matchup: Matchup, append: boolean) => void;
  onOpen: (index: number) => void;
}) {
  const [week, setWeek] = useState("");
  const [preview, setPreview] = useState<Scoreboard | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const validWeek =
    week === "" ||
    (Number.isInteger(Number(week)) && Number(week) >= 1 && Number(week) <= 60);
  const existingIndex = preview
    ? matchups.findIndex(
        (matchup) =>
          matchup.yahoo?.week === preview.week ||
          (matchup.start === preview.starts_on &&
            matchup.end === preview.ends_on),
      )
    : -1;
  const savedElsewhere = existingIndex >= 0 && existingIndex !== selectedIndex;
  const canAppend = preview?.before_start && existingIndex < 0;
  const startAtZero =
    preview?.before_start &&
    preview.own &&
    preview.opponent &&
    Object.keys(preview.category_results).length === 0 &&
    [preview.own, preview.opponent].every(({ totals, reported_rates }) =>
      [...Object.values(totals), ...Object.values(reported_rates)].every(
        (value) => value === 0,
      ),
    );

  async function load() {
    setBusy(true);
    setError("");
    setPreview(null);
    const endpoint = `/yahoo/managed-teams/${managedId}/scoreboard`;
    try {
      setPreview(
        await profileRequest<Scoreboard>(
          week ? `${endpoint}?week=${Number(week)}` : endpoint,
        ),
      );
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Could not load the Yahoo scoreboard.",
      );
    } finally {
      setBusy(false);
    }
  }

  function apply(append: boolean) {
    if (
      !preview?.own ||
      !preview.opponent ||
      !preview.starts_on ||
      !preview.ends_on
    )
      return;
    const matchup: Matchup = {
      label: `Week ${preview.week} vs ${preview.opponent.name}`,
      start: preview.starts_on,
      end: preview.ends_on,
      score: startAtZero
        ? [zeroTotals(), zeroTotals()]
        : [inputs(preview.own.totals), inputs(preview.opponent.totals)],
      remaining: [{}, {}],
      starts: {},
      yahooOpponentId: preview.opponent_team_id ?? null,
      yahoo: {
        week: preview.week,
        observed_at: preview.observed_at,
        reported_rates: [
          preview.own.reported_rates,
          preview.opponent.reported_rates,
        ],
        category_results: preview.category_results,
        final_result: preview.final_result,
      },
    };
    onApply(preview.mode, matchup, append);
    setPreview(null);
  }

  return (
    <details className="explanation">
      <summary>Load a Yahoo scoreboard</summary>
      <div className="research-filters">
        <label>
          Yahoo matchup week
          <input
            type="number"
            min={1}
            max={60}
            step={1}
            value={week}
            placeholder="Current week"
            disabled={busy}
            onChange={(event) => {
              setWeek(event.target.value);
              setPreview(null);
              setError("");
            }}
          />
        </label>
        <button
          type="button"
          className="button"
          disabled={busy || !validWeek}
          onClick={() => void load()}
        >
          Preview Yahoo scoreboard
        </button>
      </div>
      {busy && <p role="status">Reading the Yahoo scoreboard…</p>}
      {error && <p role="alert">{error}</p>}
      {preview?.status === "no_matchup" && (
        <p>Yahoo lists no opponent for this team in week {preview.week}.</p>
      )}
      {preview?.own && preview.opponent && (
        <>
          <p>
            Week {preview.week} · {preview.own.name} vs {preview.opponent.name}
          </p>
          <p className="fine-print">
            {preview.starts_on} through {preview.ends_on}
            {startAtZero && " · Both scores start at zero"}
          </p>
          {savedElsewhere ? (
            <button
              type="button"
              className="button"
              onClick={() => onOpen(existingIndex)}
            >
              Open saved matchup
            </button>
          ) : (
            <>
              <div className="research-filters">
                <button
                  type="button"
                  className="button"
                  onClick={() => apply(false)}
                >
                  Use Yahoo scoreboard
                </button>
                {canAppend && (
                  <button
                    type="button"
                    className="button"
                    onClick={() => apply(true)}
                  >
                    Add as upcoming matchup
                  </button>
                )}
              </div>
              <p className="fine-print">
                Using the scoreboard on this matchup replaces its saved inputs.
              </p>
            </>
          )}
        </>
      )}
    </details>
  );
}
