import { platformName, type Platform } from "../teamSelection";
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
}: {
  plans: ManualPlan[];
  snapshotId: string;
}) {
  if (!plans.length) return null;
  return (
    <details className="explanation team-settings">
      <summary>Saved manual plans ({plans.length})</summary>
      <p className="fine-print">
        Saved in this browser. Verify each plan in the provider before acting.
      </p>
      {plans.map((plan) => (
        <details className="explanation" key={planIdentity(plan)}>
          <summary>
            {plan.addName} for {plan.dropName} · Not submitted
          </summary>
          {plan.snapshotId !== snapshotId && (
            <p className="coverage-note">
              Based on an earlier roster snapshot.
            </p>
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
        </details>
      ))}
    </details>
  );
}
