import { seasonLabel, teamName, type Managed } from "../teamSelection";

export interface Check {
  key: string;
  state: "verified" | "review" | "blocked";
  detail: string;
}

export interface HandoffEvidence {
  settings_version: number;
  availability: "available" | "waivers" | "owned" | "unknown";
  availability_observed_at: string | null;
  drop_slot: string | null;
  incoming_eligibility: string[] | null;
  checks: Check[];
  incoming: { name: string } | null;
  outgoing: { name: string } | null;
}

export interface ManualPlan {
  snapshotId: string;
  addId: string;
  dropId: string;
  addName: string;
  dropName: string;
  account: string;
  team: string;
  league: string;
  season: string;
  slot: string;
  availability: "available" | "waivers";
  checkedAt: string;
  settingsVersion: number;
  eligibility: string[];
  checks: Check[];
  status: "not_submitted";
}

const prefix = (teamId: string) =>
  `rosteriq.manualPlans.v1.${encodeURIComponent(teamId)}.`;

export const planIdentity = (plan: ManualPlan) =>
  [plan.snapshotId, plan.addId, plan.dropId, plan.availability]
    .map(encodeURIComponent)
    .join("/");

export function makePlan(
  team: Managed,
  snapshotId: string,
  addId: string,
  dropId: string,
  result: HandoffEvidence,
): ManualPlan | null {
  if (
    !result.incoming ||
    !result.outgoing ||
    (result.availability !== "available" &&
      result.availability !== "waivers") ||
    !result.availability_observed_at ||
    !result.drop_slot ||
    result.checks.some((check) => check.state === "blocked")
  ) {
    return null;
  }
  return {
    snapshotId,
    addId,
    dropId,
    addName: result.incoming.name,
    dropName: result.outgoing.name,
    account: team.account.display_name || "Saved account",
    team: teamName(team),
    league: team.league.name || "Unnamed league",
    season: seasonLabel(team),
    slot: result.drop_slot,
    availability: result.availability,
    checkedAt: result.availability_observed_at,
    settingsVersion: result.settings_version,
    eligibility: [...(result.incoming_eligibility ?? [])].sort(),
    checks: result.checks
      .filter((check) => check.key !== "scoring")
      .sort((first, second) => first.key.localeCompare(second.key)),
    status: "not_submitted",
  };
}

export function unchangedPlan(previous: ManualPlan, refreshed: ManualPlan) {
  const { checkedAt: previousTime, ...previousDetails } = previous;
  const { checkedAt: refreshedTime, ...refreshedDetails } = refreshed;
  return (
    Date.parse(refreshedTime) >= Date.parse(previousTime) &&
    JSON.stringify(previousDetails) === JSON.stringify(refreshedDetails)
  );
}

function validPlan(plan: ManualPlan | null): plan is ManualPlan {
  return !!(
    plan &&
    plan.status === "not_submitted" &&
    (plan.availability === "available" || plan.availability === "waivers") &&
    [
      plan.snapshotId,
      plan.addId,
      plan.dropId,
      plan.addName,
      plan.dropName,
      plan.account,
      plan.team,
      plan.league,
      plan.season,
      plan.slot,
      plan.checkedAt,
    ].every((value) => typeof value === "string") &&
    typeof plan.settingsVersion === "number" &&
    Number.isFinite(Date.parse(plan.checkedAt)) &&
    Array.isArray(plan.eligibility) &&
    plan.eligibility.every((value) => typeof value === "string") &&
    Array.isArray(plan.checks) &&
    plan.checks.every(
      (check) =>
        check &&
        typeof check.key === "string" &&
        typeof check.detail === "string" &&
        (check.state === "verified" || check.state === "review"),
    )
  );
}

export function readPlans(teamId: string) {
  const plans: ManualPlan[] = [];
  try {
    for (let i = 0; i < localStorage.length; i += 1) {
      const key = localStorage.key(i);
      if (!key?.startsWith(prefix(teamId))) continue;
      try {
        const plan = JSON.parse(localStorage.getItem(key) ?? "null");
        if (validPlan(plan)) plans.push(plan);
      } catch {
        // An invalid entry does not hide the other saved plans.
      }
    }
  } catch {
    return [];
  }
  return plans.sort(
    (first, second) =>
      Date.parse(second.checkedAt) - Date.parse(first.checkedAt),
  );
}

export function savePlan(teamId: string, plan: ManualPlan) {
  // One key per selection avoids rewriting the history when another tab saves a different move.
  const key = prefix(teamId) + planIdentity(plan);
  const plans = readPlans(teamId);
  const existing = plans.find(
    (entry) => planIdentity(entry) === planIdentity(plan),
  );
  if (existing && unchangedPlan(existing, plan)) return plans;
  localStorage.setItem(key, JSON.stringify(plan));
  return readPlans(teamId);
}
