import { planIdentity, type ManualPlan } from "./manualPlans";

export const outcomeLabels = {
  completed: "Completed",
  pending: "Pending",
  rejected: "Rejected",
  canceled: "Canceled",
} as const;

export type OutcomeStatus = keyof typeof outcomeLabels;

interface ManualOutcome {
  status: OutcomeStatus;
  recordedAt: string;
}

const outcomeKey = (teamId: string, plan: ManualPlan) =>
  `rosteriq.manualOutcomes.v1.${encodeURIComponent(teamId)}.${planIdentity(plan)}`;

export function readOutcome(
  teamId: string,
  plan: ManualPlan,
): ManualOutcome | null {
  try {
    const outcome = JSON.parse(
      localStorage.getItem(outcomeKey(teamId, plan)) ?? "null",
    );
    if (
      typeof outcome?.status === "string" &&
      Object.hasOwn(outcomeLabels, outcome.status) &&
      typeof outcome.recordedAt === "string" &&
      Number.isFinite(Date.parse(outcome.recordedAt))
    ) {
      return outcome;
    }
  } catch {
    // An unreadable outcome leaves the saved plan available.
  }
  return null;
}

export function saveOutcome(
  teamId: string,
  plan: ManualPlan,
  status: OutcomeStatus | "",
) {
  const key = outcomeKey(teamId, plan);
  if (!status) {
    localStorage.removeItem(key);
    return null;
  }
  const existing = readOutcome(teamId, plan);
  if (existing?.status === status) return existing;
  const outcome = { status, recordedAt: new Date().toISOString() };
  localStorage.setItem(key, JSON.stringify(outcome));
  return outcome;
}
