import type { Check } from "./handoff/manualPlans";

interface ObservedPlayer {
  name: string;
  games: number;
  scoring_issues: string[];
}

interface Impact {
  key: string;
  direction: "higher" | "lower" | null;
  unit: "total" | "percent";
  gained: number | null;
  lost: number | null;
  roster_change: number | null;
}

interface Evidence {
  incoming: ObservedPlayer;
  outgoing: ObservedPlayer;
  scoring_format: string | null;
  points_average_change: number | null;
  categories: Impact[];
  checks: Check[];
}

function edge(delta: number | null, direction: Impact["direction"]) {
  if (delta == null || !Number.isFinite(delta) || !direction) return "unknown";
  if (Math.abs(delta) < 1e-9) return "tie";
  const improvement = direction === "higher" ? delta : -delta;
  return improvement > 0 ? "gain" : "loss";
}

export function rosterFit(
  evidence: Evidence,
  priorities: string[],
  priorityLabel = "your priorities",
) {
  const { incoming, outgoing, categories, scoring_format, checks } = evidence;
  if (checks.some((check) => check.state === "blocked")) return null;
  if (
    !incoming.games ||
    !outgoing.games ||
    incoming.scoring_issues.length ||
    outgoing.scoring_issues.length ||
    checks.some(
      (check) => check.key === "scoring" && check.state !== "verified",
    )
  ) {
    return {
      title: "No recommendation",
      reason: "Game or scoring evidence is incomplete.",
    };
  }
  if (scoring_format === "points") {
    const delta = evidence.points_average_change;
    if (delta == null || !Number.isFinite(delta)) return null;
    const margin = Math.abs(delta).toLocaleString(undefined, {
      maximumFractionDigits: 2,
    });
    if (Math.abs(delta) < 0.005)
      return {
        title: "Even on league points",
        reason: "The per-game difference rounds to zero.",
      };
    return {
      title: `Points edge · ${delta > 0 ? incoming.name : outgoing.name}`,
      reason: `${margin} more points per game under your league scoring.`,
    };
  }
  if (
    !["categories", "rotisserie"].includes(scoring_format ?? "") ||
    !categories.length
  )
    return null;

  // Match the replacement rankings. Counts use equal game exposure, while
  // percentages depend on the entire roster's makes and attempts.
  const selected = new Set(
    priorities.length ? priorities : categories.map((item) => item.key),
  );
  const gains: string[] = [];
  const losses: string[] = [];
  const unknown: string[] = [];
  for (const key of selected) {
    const item = categories.find((category) => category.key === key);
    if (!item) {
      unknown.push(key);
      continue;
    }
    const delta =
      item.unit === "percent"
        ? item.roster_change
        : item.gained == null || item.lost == null
          ? null
          : item.gained / incoming.games - item.lost / outgoing.games;
    const outcome = edge(delta, item.direction);
    if (outcome === "gain") gains.push(key);
    if (outcome === "loss") losses.push(key);
    if (outcome === "unknown") unknown.push(key);
  }
  const scope = priorities.length ? priorityLabel : "league categories";
  const title = unknown.length
    ? "No recommendation"
    : gains.length === losses.length
      ? `Even on ${scope}`
      : `Better fit for ${scope} · ${gains.length > losses.length ? incoming.name : outgoing.name}`;
  const reason = [
    gains.length && `${incoming.name} helps ${gains.join(", ")}.`,
    losses.length && `${outgoing.name} helps ${losses.join(", ")}.`,
    unknown.length && `Missing evidence for ${unknown.join(", ")}.`,
    "Each category counts once. Counting stats use per-game averages and shooting uses roster percentages.",
  ]
    .filter(Boolean)
    .join(" ");
  return { title, reason };
}
