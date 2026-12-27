import { useState } from "react";
import { platformName, type Platform } from "../teamSelection";
import {
  outcomeLabels,
  readOutcome,
  saveOutcome,
  type OutcomeStatus,
} from "./manualOutcomes";
import { planIdentity, type ManualPlan } from "./manualPlans";

const providerLinks: Record<Platform, string> = {
  espn: "https://fantasy.espn.com/football/",
  yahoo: "https://basketball.fantasysports.yahoo.com/",
  sleeper: "https://sleeper.com/fantasy-football",
};

function PlanDetails({ plan }: { plan: ManualPlan }) {
  return (
    <>
      <dl className="settings-fields">
        <div>
          <dt>Account</dt>
          <dd>{plan.account}</dd>
        </div>
        <div>
          <dt>Team</dt>
          <dd>{plan.team}</dd>
        </div>
        <div>
          <dt>League</dt>
          <dd>
            {plan.league} · {plan.season}
          </dd>
        </div>
        <div>
          <dt>{plan.availability === "waivers" ? "Waiver claim" : "Add"}</dt>
          <dd>{plan.addName}</dd>
        </div>
        <div>
          <dt>Drop</dt>
          <dd>
            {plan.dropName} · vacates {plan.slot}
          </dd>
        </div>
        <div>
          <dt>Eligible positions</dt>
          <dd>{plan.eligibility.join("/") || "Unknown"}</dd>
        </div>
      </dl>
      <p className="fine-print">
        Settings v{plan.settingsVersion} · Checked{" "}
        {new Date(plan.checkedAt).toLocaleString()}
      </p>
    </>
  );
}

export function ManualHandoff({
  platform,
  plan,
  busy,
  onSave,
}: {
  platform: Platform;
  plan: ManualPlan | null;
  busy: boolean;
  onSave: () => void;
}) {
  const provider = platformName[platform];
  return (
    <section className="explanation team-settings" aria-label="Manual handoff">
      <h3>Manual handoff</h3>
      <p className="fine-print">
        Open {provider} and confirm any move there. Check current roster locks
        and waiver terms on the provider screen.
      </p>
      {plan && <PlanDetails plan={plan} />}
      <div className="team-actions">
        {plan && (
          <button
            className="button"
            type="button"
            disabled={busy}
            onClick={onSave}
          >
            Save manual plan
          </button>
        )}
        <a
          className="button"
          href={providerLinks[platform]}
          target="_blank"
          rel="noreferrer noopener"
        >
          Open {provider} Fantasy
        </a>
      </div>
    </section>
  );
}

export function ManualPlanHistory({
  plans,
  snapshotId,
  teamId,
}: {
  plans: ManualPlan[];
  snapshotId: string;
  teamId: string;
}) {
  if (!plans.length) return null;
  return (
    <details className="explanation team-settings">
      <summary>Saved manual plans ({plans.length})</summary>
      <p className="fine-print">
        Saved in this browser. Verify each plan in the provider before acting.
      </p>
      {plans.map((plan) => (
        <SavedPlan
          key={planIdentity(plan)}
          plan={plan}
          teamId={teamId}
          earlierSnapshot={plan.snapshotId !== snapshotId}
        />
      ))}
    </details>
  );
}

function SavedPlan({
  plan,
  teamId,
  earlierSnapshot,
}: {
  plan: ManualPlan;
  teamId: string;
  earlierSnapshot: boolean;
}) {
  const [outcome, setOutcome] = useState(() => readOutcome(teamId, plan));
  const [selected, setSelected] = useState<OutcomeStatus | "">(
    outcome?.status ?? "",
  );
  const [message, setMessage] = useState("");

  function record() {
    try {
      setOutcome(saveOutcome(teamId, plan, selected));
      setMessage(
        selected
          ? "Outcome recorded in this browser."
          : "Recorded outcome cleared.",
      );
    } catch {
      setMessage("Could not save the outcome in this browser.");
    }
  }

  return (
    <details className="explanation">
      <summary>
        {plan.addName} for {plan.dropName} ·{" "}
        {outcome
          ? `${outcomeLabels[outcome.status]} (self-reported)`
          : "No outcome recorded"}
      </summary>
      {earlierSnapshot && (
        <p className="coverage-note">Based on an earlier roster snapshot.</p>
      )}
      <PlanDetails plan={plan} />
      {plan.checks.length > 0 && (
        <ul>
          {plan.checks.map((check) => (
            <li key={check.key}>
              {check.state === "review" ? "Review" : "Verified"} ·{" "}
              {check.detail}
            </li>
          ))}
        </ul>
      )}
      <p className="fine-print">
        Record what you saw in the fantasy app. This is your own record.
      </p>
      {outcome && (
        <p className="fine-print">
          Recorded {new Date(outcome.recordedAt).toLocaleString()}
        </p>
      )}
      <div className="research-filters">
        <label>
          Outcome in fantasy app
          <select
            value={selected}
            onChange={(event) => {
              setSelected(event.target.value as OutcomeStatus | "");
              setMessage("");
            }}
          >
            <option value="">No outcome recorded</option>
            {Object.entries(outcomeLabels).map(([status, label]) => (
              <option key={status} value={status}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button
          className="button"
          type="button"
          onClick={record}
          disabled={selected === (outcome?.status ?? "")}
        >
          {selected ? "Save outcome" : "Clear outcome"}
        </button>
      </div>
      {message && <p role="status">{message}</p>}
    </details>
  );
}
