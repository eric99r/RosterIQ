import type { WaiverScenario } from "./model";

function storageKey(managedId: string) {
  return `rosteriq.waiverScenarios.v1.${managedId}`;
}

function isScenario(value: unknown): value is WaiverScenario {
  if (!value || typeof value !== "object") return false;
  const scenario = value as Partial<WaiverScenario>;
  const pickup = scenario.pickup;
  return (
    (scenario.targetCategories === undefined ||
      (Array.isArray(scenario.targetCategories) &&
        scenario.targetCategories.every((key) => typeof key === "string"))) &&
    typeof scenario.dropId === "string" &&
    typeof scenario.dropName === "string" &&
    typeof scenario.from === "string" &&
    typeof scenario.through === "string" &&
    typeof scenario.offset === "number" &&
    scenario.offset >= 0 &&
    scenario.offset <= 10000 &&
    scenario.offset % 25 === 0 &&
    !!pickup &&
    typeof pickup.asset_id === "string" &&
    typeof pickup.name === "string" &&
    (pickup.availability === "available" ||
      pickup.availability === "waivers") &&
    Array.isArray(pickup.categories) &&
    pickup.categories.every(
      (category) => !!category && typeof category === "object",
    )
  );
}

export function readSavedWaivers(
  managedId: string,
  snapshotId: string,
): WaiverScenario[] {
  try {
    const data = JSON.parse(
      localStorage.getItem(storageKey(managedId)) ?? "null",
    );
    return data?.snapshotId === snapshotId && Array.isArray(data.scenarios)
      ? data.scenarios.filter(isScenario).slice(0, 2)
      : [];
  } catch {
    return [];
  }
}

export function saveWaivers(
  managedId: string,
  snapshotId: string,
  scenarios: WaiverScenario[],
) {
  if (scenarios.length) {
    localStorage.setItem(
      storageKey(managedId),
      JSON.stringify({ snapshotId, scenarios }),
    );
  } else {
    localStorage.removeItem(storageKey(managedId));
  }
}
