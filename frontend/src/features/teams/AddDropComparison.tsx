import { useState } from "react";
import { readCategoryPriorities } from "./categoryPriorities";
import { ManualHandoff, ManualPlanHistory } from "./handoff/ManualHandoff";
import {
  makePlan,
  readPlans,
  savePlan,
  unchangedPlan,
  type HandoffEvidence,
} from "./handoff/manualPlans";
import MatchupPlanner from "./matchup/MatchupPlanner";
import type { WaiverTargeting } from "./matchup/MatchupWaiverTargets";
import type { WaiverScenario } from "./matchup/model";
import { profileRequest } from "./profileApi";
import { rosterFit } from "./rosterFit";
import ReplacementRankings, {
  SlotMoves,
  type Rankings,
  type SlotMove,
} from "./ReplacementRankings";
import type { Managed } from "./teamSelection";

interface Candidates {
  provider_status: "checked" | "unavailable" | "unsupported" | "needs_snapshot";
  next_offset: number | null;
  entries: {
    asset_id: string;
    name: string;
    status: "owned" | "available" | "waivers";
    eligible_positions: string[] | null;
  }[];
}

interface Sample {
  name: string;
  games: number;
  from_date: string | null;
  through_date: string | null;
  points_total: number | null;
  points_average: number | null;
  scoring_issues: string[];
  schedule_team: string | null;
  schedule: { date: string; opponent: string; season_type: string }[];
}

interface Result extends HandoffEvidence {
  slot_moves?: SlotMove[];
  season: number;
  league_size: number | null;
  scoring_format: string | null;
  incoming: Sample | null;
  outgoing: Sample | null;
  points_total_change: number | null;
  points_average_change: number | null;
  categories: {
    key: string;
    direction: "higher" | "lower" | null;
    unit: "total" | "percent";
    gained: number | null;
    lost: number | null;
    change: number | null;
    roster_before: number | null;
    roster_after: number | null;
    roster_change: number | null;
  }[];
}

const number = (value: number | null, unit = "") =>
  value === null
    ? "Unavailable"
    : value.toLocaleString(undefined, { maximumFractionDigits: 2 }) + unit;
const checkLabels = {
  verified: "Verified",
  review: "Review",
  blocked: "Blocked",
};
const unavailable = {
  unavailable:
    "The provider availability check failed. Try again or verify in the provider app.",
  needs_snapshot: "Sync a fresh, league-wide roster before comparing a move.",
  unsupported:
    "Sleeper supplies roster ownership. Free-agent and waiver status can be verified in Sleeper.",
} as const;

function SampleCard({ side, sample }: { side: string; sample: Sample }) {
  return (
    <section aria-label={`${side} sample`}>
      <h4>
        {side} {sample.name}
      </h4>
      <p>
        {sample.games} observed games
        {sample.from_date &&
          ` · ${sample.from_date} through ${sample.through_date}`}
      </p>
      {sample.scoring_issues.length > 0 && (
        <details>
          <summary>Scoring gaps</summary>
          <ul>
            {sample.scoring_issues.map((issue) => (
              <li key={issue}>{issue}</li>
            ))}
          </ul>
        </details>
      )}
      {sample.schedule.length > 0 ? (
        <>
          <h5>
            Scheduled dates for {sample.schedule_team}, last observed team
          </h5>
          <ul>
            {sample.schedule.map((game) => (
              <li key={`${game.date}-${game.opponent}`}>
                {game.date} vs. {game.opponent}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="fine-print">
          No upcoming schedule dates found for this sample.
        </p>
      )}
    </section>
  );
}

function ComparisonResult({
  result,
  priorities,
  board = false,
  title = "Historical comparison",
}: {
  result: Result;
  priorities: string[];
  board?: boolean;
  title?: string;
}) {
  const { incoming, outgoing } = result;
  const fit =
    incoming && outgoing
      ? rosterFit(
          { ...result, incoming, outgoing },
          priorities,
          board ? "board focus" : undefined,
        )
      : null;
  return (
    <>
      {fit && (
        <section className="roster-fit" aria-label="Historical team fit">
          <small>Historical team fit</small>
          <strong>{fit.title}</strong>
          <p>{fit.reason}</p>
          {result.checks.some((check) => check.state === "review") && (
            <p>Review the league checks below before making a move.</p>
          )}
        </section>
      )}
      <p className="fine-print">
        {result.season} · Settings v{result.settings_version} ·{" "}
        {result.league_size
          ? `${result.league_size} teams`
          : "League size unknown"}
        {result.availability_observed_at &&
          ` · Availability checked ${new Date(result.availability_observed_at).toLocaleString()}`}
      </p>
      {result.incoming_eligibility?.length ? (
        <p className="fine-print">
          Provider positions {result.incoming_eligibility.join("/")}
        </p>
      ) : null}
      <ul className="comparison-checks" aria-label="Move checks">
        {result.checks.map((check) => (
          <li key={check.key}>
            <strong>{checkLabels[check.state]}</strong> {check.detail}
          </li>
        ))}
      </ul>
      {incoming && outgoing && (
        <>
          <h3>{title}</h3>
          <p className="fine-print">
            Regular-season games in the selected window. Complete any move in
            your fantasy provider.
          </p>
          <div className="settings-review">
            <SampleCard side="Add" sample={incoming} />
            <SampleCard side="Drop" sample={outgoing} />
          </div>
          {result.scoring_format === "points" && (
            <div className="table-scroll">
              <table className="research-table">
                <caption>League points</caption>
                <thead>
                  <tr>
                    <th>Measure</th>
                    <th>Gained</th>
                    <th>Lost</th>
                    <th>Change</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th>Observed total</th>
                    <td>{number(incoming.points_total)}</td>
                    <td>{number(outgoing.points_total)}</td>
                    <td>{number(result.points_total_change)}</td>
                  </tr>
                  <tr>
                    <th>Per game</th>
                    <td>{number(incoming.points_average)}</td>
                    <td>{number(outgoing.points_average)}</td>
                    <td>{number(result.points_average_change)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}
          {result.categories.length > 0 && (
            <>
              <p className="fine-print">
                Shooting percentages combine makes and attempts across the
                current roster, including bench players.
                {!board &&
                  priorities.length > 0 &&
                  " Personal priorities are saved in this browser."}
              </p>
              <div className="table-scroll">
                <table className="research-table">
                  <caption>Historical category contributions</caption>
                  <thead>
                    <tr>
                      <th>Category</th>
                      <th>Gained</th>
                      <th>Lost</th>
                      <th>Counting change</th>
                      <th>Roster before</th>
                      <th>Roster after</th>
                      <th>Roster change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.categories.map((item) => (
                      <tr key={item.key}>
                        <th scope="row">
                          {item.key} · {item.direction ?? "Direction unknown"}
                          {priorities.includes(item.key) && (
                            <small className="league-badge">
                              {board ? "Board focus" : "Personal priority"}
                            </small>
                          )}
                        </th>
                        <td>
                          {number(
                            item.gained,
                            item.unit === "percent" ? "%" : "",
                          )}
                        </td>
                        <td>
                          {number(
                            item.lost,
                            item.unit === "percent" ? "%" : "",
                          )}
                        </td>
                        <td>
                          {item.unit === "percent" ? "—" : number(item.change)}
                        </td>
                        <td>
                          {item.unit === "percent"
                            ? number(item.roster_before, "%")
                            : "—"}
                        </td>
                        <td>
                          {item.unit === "percent"
                            ? number(item.roster_after, "%")
                            : "—"}
                        </td>
                        <td>
                          {item.unit === "percent"
                            ? number(item.roster_change, " pp")
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </>
  );
}

interface PreviewContext {
  managedId: string;
  snapshotId: string;
  offset: number;
  from: string;
  through: string;
}

function requestPreview(
  { managedId, snapshotId, offset, from, through }: PreviewContext,
  incoming: string,
  outgoing: string,
) {
  const params = new URLSearchParams({
    snapshot_id: snapshotId,
    add_id: incoming,
    drop_id: outgoing,
    availability_offset: String(offset),
  });
  if (from) params.set("date_from", from);
  if (through) params.set("date_to", through);
  return profileRequest<Result>(
    `/managed-teams/${managedId}/add-drop-comparison?${params}`,
  );
}

type Choice = { id: string; name: string };

export function SelectedMovePreview({
  pickups,
  roster,
  boardFocus,
  ...context
}: PreviewContext & {
  pickups: Choice[];
  roster: Choice[];
  boardFocus?: string[];
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Result | null>(null);

  async function preview(add: Choice, drop: Choice) {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await requestPreview(context, add.id, drop.id));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not preview this move.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (!pickups.length || !roster.length) {
    return (
      <p className="fine-print">
        To preview a move, compare someone on your roster with a free agent or
        waiver candidate on the checked provider page.
      </p>
    );
  }
  return (
    <section aria-label="Roster impact">
      <h3>Preview a roster move</h3>
      <p className="fine-print">
        Uses your league settings and selected dates. Your roster stays
        unchanged.
      </p>
      <div className="team-actions">
        {pickups.flatMap((add) =>
          roster.map((drop) => (
            <button
              className="button"
              key={add.id + drop.id}
              disabled={busy}
              onClick={() => void preview(add, drop)}
            >
              Preview adding {add.name} and dropping {drop.name}
            </button>
          )),
        )}
      </div>
      {busy && <p role="status">Checking league evidence…</p>}
      {error && <p role="alert">{error}</p>}
      {result && (
        <ComparisonResult
          result={result}
          title="Historical roster impact"
          board={!!boardFocus}
          priorities={boardFocus ?? readCategoryPriorities(context.managedId)}
        />
      )}
      {result?.slot_moves && <SlotMoves moves={result.slot_moves} />}
    </section>
  );
}

export default function AddDropComparison({
  team,
  snapshotId,
  roster,
  categoryKeys = [],
  waiverScenarios,
  onClearWaivers,
  waiverSaveError,
  waiverTargeting,
}: {
  team: Managed;
  snapshotId: string;
  categoryKeys?: string[];
  waiverScenarios?: WaiverScenario[];
  onClearWaivers?: () => void;
  waiverSaveError?: boolean;
  waiverTargeting?: WaiverTargeting;
  roster: {
    canonical_id: string | null;
    name: string;
    slot: string;
    slot_kind: string;
  }[];
}) {
  const managedId = team.id;
  const [page, setPage] = useState<Candidates | null>(null);
  const [offset, setOffset] = useState(0);
  const [incoming, setIncoming] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [rankings, setRankings] = useState<Rankings | null>(null);
  const [plans, setPlans] = useState(() => readPlans(managedId));
  const [notice, setNotice] = useState("");
  const plan = result
    ? makePlan(team, snapshotId, incoming, outgoing, result)
    : null;
  const root = `/managed-teams/${managedId}`;
  const invalidDate = Boolean(from && through && from > through);
  const candidates =
    page?.entries.filter((entry) => entry.status !== "owned") ?? [];
  const droppable = roster.filter(
    (entry) =>
      entry.canonical_id && ["starter", "bench"].includes(entry.slot_kind),
  );

  async function loadCandidates(next: number) {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    setRankings(null);
    try {
      const params = new URLSearchParams({
        snapshot_id: snapshotId,
        availability_offset: String(next),
      });
      setPage(
        await profileRequest<Candidates>(`${root}/research-context?${params}`),
      );
      setOffset(next);
      setIncoming("");
    } catch (err) {
      setPage(null);
      setError(
        err instanceof Error
          ? err.message
          : "Could not load provider candidates.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function rankCandidates() {
    setBusy(true);
    setError("");
    setRankings(null);
    const params = new URLSearchParams({
      snapshot_id: snapshotId,
      drop_id: outgoing,
      availability_offset: String(offset),
    });
    if (from) params.set("date_from", from);
    if (through) params.set("date_to", through);
    for (const key of readCategoryPriorities(managedId)) {
      if (categoryKeys.includes(key)) params.append("priority", key);
    }
    try {
      const ranked = await profileRequest<Rankings>(
        `${root}/replacement-rankings?${params}`,
      );
      setRankings(ranked);
      if (ranked.provider_status === "checked") {
        setPage({
          provider_status: "checked",
          next_offset: ranked.next_offset,
          entries: ranked.items.map(({ asset_id, name, availability }) => ({
            asset_id,
            name,
            status: availability,
            eligible_positions: null,
          })),
        });
        if (!ranked.items.some((item) => item.asset_id === incoming)) {
          setIncoming("");
          setResult(null);
        }
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not rank candidates.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function compare(save = false) {
    setBusy(true);
    setError("");
    setNotice("");
    if (!save) setResult(null);
    try {
      const refreshed = await requestPreview(
        { managedId, snapshotId, offset, from, through },
        incoming,
        outgoing,
      );
      setResult(refreshed);
      if (save) {
        const verified = makePlan(
          team,
          snapshotId,
          incoming,
          outgoing,
          refreshed,
        );
        if (!plan || !verified || !unchangedPlan(plan, verified)) {
          setError(
            "League evidence changed. Review the refreshed comparison before saving.",
          );
        } else {
          try {
            setPlans(savePlan(managedId, verified));
            setNotice("Manual plan saved in this browser.");
          } catch {
            setError("This browser could not save the manual plan.");
          }
        }
      }
    } catch (err) {
      if (save) setResult(null);
      setError(
        err instanceof Error
          ? err.message
          : "Could not compare the selected players.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="catalog team-roster" aria-label="Add/drop comparison">
      <div className="section-heading">
        <h2>Add/drop comparison</h2>
      </div>
      <p className="fine-print">
        Compare a league-available player with a roster player using observed
        games.
      </p>
      <button
        className="button"
        disabled={busy}
        onClick={() => void loadCandidates(0)}
      >
        Check available players
      </button>
      {busy && <p role="status">Checking league evidence…</p>}
      {error && <p role="alert">{error}</p>}
      {page && page.provider_status !== "checked" && (
        <p>{unavailable[page.provider_status]}</p>
      )}
      {page?.provider_status === "checked" && (
        <>
          <div className="team-actions">
            {offset > 0 && (
              <button
                className="button"
                disabled={busy}
                onClick={() => void loadCandidates(offset - 25)}
              >
                Previous candidates
              </button>
            )}
            {page.next_offset !== null && (
              <button
                className="button"
                disabled={busy}
                onClick={() => void loadCandidates(page.next_offset ?? 0)}
              >
                Next candidates
              </button>
            )}
          </div>
          {!candidates.length && (
            <p>
              No matched free agents or waiver candidates on this provider page.
            </p>
          )}
          {!droppable.length && (
            <p>No matched active or bench players on the current roster.</p>
          )}
          {candidates.length > 0 && droppable.length > 0 && (
            <div className="research-filters">
              <label>
                Player to add
                <select
                  value={incoming}
                  disabled={busy}
                  onChange={(event) => {
                    setIncoming(event.target.value);
                    setResult(null);
                  }}
                >
                  <option value="">Choose candidate</option>
                  {candidates.map((entry) => (
                    <option key={entry.asset_id} value={entry.asset_id}>
                      {entry.name} ·{" "}
                      {entry.status === "available" ? "Free agent" : "Waivers"}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Player to drop
                <select
                  value={outgoing}
                  disabled={busy}
                  onChange={(event) => {
                    setOutgoing(event.target.value);
                    setResult(null);
                    setRankings(null);
                  }}
                >
                  <option value="">Choose roster player</option>
                  {droppable.map((entry) => (
                    <option
                      key={entry.canonical_id}
                      value={entry.canonical_id ?? ""}
                    >
                      {entry.name} · {entry.slot}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                From date
                <input
                  type="date"
                  value={from}
                  max={through || undefined}
                  disabled={busy}
                  onChange={(event) => {
                    setFrom(event.target.value);
                    setResult(null);
                    setRankings(null);
                  }}
                />
              </label>
              <label>
                Through date
                <input
                  type="date"
                  value={through}
                  min={from || undefined}
                  disabled={busy}
                  onChange={(event) => {
                    setThrough(event.target.value);
                    setResult(null);
                    setRankings(null);
                  }}
                />
              </label>
              <button
                className="button"
                disabled={busy || !incoming || !outgoing || invalidDate}
                onClick={() => void compare()}
              >
                Compare move
              </button>
              {categoryKeys.length > 0 && (
                <button
                  className="button"
                  disabled={busy || !outgoing || invalidDate}
                  onClick={() => void rankCandidates()}
                >
                  Rank NBA replacements
                </button>
              )}
            </div>
          )}
        </>
      )}
      {invalidDate && (
        <p role="alert">From date must be on or before through date.</p>
      )}
      {rankings && (
        <ReplacementRankings
          result={rankings}
          onChoose={(id) => {
            setIncoming(id);
            setResult(null);
          }}
        />
      )}
      {result && (
        <ComparisonResult
          result={result}
          priorities={readCategoryPriorities(managedId)}
        />
      )}
      {result?.slot_moves && <SlotMoves moves={result.slot_moves} />}
      <ManualHandoff
        platform={team.league.platform}
        plan={plan}
        busy={busy}
        onSave={() => void compare(true)}
      />
      {result && notice && <p role="status">{notice}</p>}
      <ManualPlanHistory
        plans={plans}
        snapshotId={snapshotId}
        teamId={managedId}
      />
      {categoryKeys.length > 0 && (
        <MatchupPlanner
          managedId={managedId}
          yahoo={team.league.platform === "yahoo"}
          snapshotId={snapshotId}
          dropId={outgoing}
          availabilityOffset={offset}
          waiverScenarios={waiverScenarios}
          onClearWaivers={onClearWaivers}
          waiverSaveError={waiverSaveError}
          waiverTargeting={waiverTargeting}
          pickups={
            rankings?.items.filter(
              (item) =>
                item.checks.some(
                  (check) => check.key === "slot" && check.state === "verified",
                ) && item.checks.every((check) => check.state !== "blocked"),
            ) ?? []
          }
        />
      )}
    </section>
  );
}
