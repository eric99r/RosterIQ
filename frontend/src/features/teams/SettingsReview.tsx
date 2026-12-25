import { useState } from "react";
import {
  platformName,
  slotLabel,
  type Settings,
  type SettingsSource,
} from "./teamSelection";

const fieldLabel = (value: string) =>
  value.replaceAll("_", " ").replaceAll(".", " / ");
const knownScoringRules = new Map([
  ["rec", "Reception"],
  ["receptions", "Reception"],
  ["espn:53", "Reception"],
  ["pass_td", "Passing touchdown"],
  ["passing_tds", "Passing touchdown"],
  ["espn:4", "Passing touchdown"],
]);
const knownMode: Record<string, string> = {
  faab: "FAAB",
  game_start: "Game start",
  daily: "Daily",
  weekly: "Weekly",
  none: "None",
  rolling: "Rolling",
  priority: "Priority",
  other: "Other",
};

function sourceLabel(source?: SettingsSource) {
  if (source === "manual") return "Manually imported";
  return source ? `Imported from ${platformName[source]}` : "Source unverified";
}

function displayValue(value: unknown): string {
  if (value == null) return "Unknown";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function DetailsList({ data }: { data?: Record<string, unknown> | null }) {
  if (!data || !Object.keys(data).length) return null;
  return (
    <dl className="settings-fields">
      {Object.entries(data).map(([key, value]) => (
        <div key={key}>
          <dt>{fieldLabel(key)}</dt>
          <dd>{displayValue(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function limitLabel(rule?: { maximum: number | null } | null) {
  if (!rule) return "Unknown";
  return rule.maximum === null ? "Unlimited" : String(rule.maximum);
}

function ScoringWeights({ weights }: { weights: [string, number | null][] }) {
  return (
    <dl className="settings-fields">
      {weights.map(([rule, value]) => (
        <div key={rule}>
          <dt title={rule}>
            {knownScoringRules.get(rule) ?? fieldLabel(rule)}
          </dt>
          <dd>{value ?? "Unknown"}</dd>
        </div>
      ))}
    </dl>
  );
}

function readPriorities(key: string): string[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(data)
      ? data.filter((value): value is string => typeof value === "string")
      : [];
  } catch {
    return [];
  }
}

function CategoryPriorities({
  managedId,
  categories,
}: {
  managedId: string;
  categories: { key: string }[];
}) {
  const key = `rosteriq.categoryPriorities.${managedId}`;
  const [priorities, setPriorities] = useState(() => readPriorities(key));
  const [error, setError] = useState(false);
  function toggle(category: string, checked: boolean) {
    const allowed = new Set(categories.map((item) => item.key));
    const next = new Set(priorities.filter((item) => allowed.has(item)));
    if (checked) next.add(category);
    else next.delete(category);
    try {
      localStorage.setItem(key, JSON.stringify([...next]));
      setPriorities([...next]);
      setError(false);
    } catch {
      setError(true);
    }
  }

  return (
    <fieldset className="settings-priorities">
      <legend>My category priorities</legend>
      <p className="fine-print">
        Personal preferences saved in this browser for this team. Official
        scoring uses the league rules above.
      </p>
      <div>
        {categories.map((category) => (
          <label key={category.key}>
            <input
              type="checkbox"
              checked={priorities.includes(category.key)}
              onChange={(event) => toggle(category.key, event.target.checked)}
            />
            {category.key}
          </label>
        ))}
      </div>
      {error && (
        <p role="alert">This browser could not save category priorities.</p>
      )}
    </fieldset>
  );
}

export default function SettingsReview({
  version,
  source,
  managedId,
  newerVersion,
}: {
  version: Settings;
  source?: SettingsSource;
  managedId: string;
  newerVersion?: number;
}) {
  const { settings, missing_settings: missing } = version;
  const categories = settings.categories ?? [];
  const weights = Object.entries(settings.scoring_weights ?? {});
  const commonWeights = weights.filter(([rule]) => knownScoringRules.has(rule));
  const otherWeights = weights.filter(([rule]) => !knownScoringRules.has(rule));
  const modifiers = settings.scoring_modifiers;
  return (
    <details className="explanation team-settings">
      <summary>
        League settings · version {version.version} ·{" "}
        {version.configuration_complete ? "Complete" : "Incomplete"}
      </summary>
      <p className="fine-print">{sourceLabel(source)}</p>
      {newerVersion !== undefined && (
        <p className="coverage-note">
          League version {newerVersion} is newer. This review uses the settings
          saved with the displayed roster snapshot.
        </p>
      )}
      {missing.length > 0 && (
        <>
          <h3>Needs verification</h3>
          <ul>
            {missing.map((name) => (
              <li key={name}>{fieldLabel(name)}</li>
            ))}
          </ul>
        </>
      )}
      <div className="settings-review">
        <section aria-label="Scoring rules">
          <h3>Scoring rules</h3>
          <p>
            {settings.league_size == null
              ? "League size unknown"
              : `${settings.league_size} teams`}
            {" · "}
            {settings.scoring_format ?? "Scoring format unknown"}
          </p>
          {categories.length > 0 && (
            <>
              <h4>Scoring categories</h4>
              <ul>
                {categories.map((category) => (
                  <li key={category.key}>
                    {category.key} · {category.direction ?? "Direction unknown"}
                  </li>
                ))}
              </ul>
            </>
          )}
          {commonWeights.length > 0 && (
            <ScoringWeights weights={commonWeights} />
          )}
          {otherWeights.length > 0 && (
            <details>
              <summary>
                Scoring weights and bonuses ({otherWeights.length})
              </summary>
              <ScoringWeights weights={otherWeights} />
            </details>
          )}
          <h4>Separate scoring modifiers</h4>
          {!modifiers ? (
            <p>Unknown</p>
          ) : modifiers.length === 0 ? (
            <p>None recorded</p>
          ) : (
            <ul className="settings-modifiers">
              {modifiers.map((modifier, index) => (
                <li key={`${modifier.rule}-${index}`}>
                  {fieldLabel(modifier.rule)}
                  <DetailsList data={modifier.parameters} />
                </li>
              ))}
            </ul>
          )}
        </section>
        <section aria-label="Roster and league operations">
          <h3>Roster slots</h3>
          {settings.roster_slots?.length ? (
            <ul>
              {settings.roster_slots.map((slot) => (
                <li key={slot.kind + slot.slot}>
                  {slot.count} × {slot.slot} ·{" "}
                  {slotLabel[slot.kind] ?? slot.kind}
                  {slot.eligible_positions == null
                    ? " · Eligibility unknown"
                    : slot.eligible_positions.length
                      ? ` · ${slot.eligible_positions.join("/")}`
                      : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p>Roster configuration unknown.</p>
          )}
          <h3>Lineup locks</h3>
          <p>{knownMode[settings.lineup_locks?.mode ?? ""] ?? "Unknown"}</p>
          <DetailsList data={settings.lineup_locks?.details} />
          <h3>Waivers</h3>
          <p>{knownMode[settings.waivers?.mode ?? ""] ?? "Unknown"}</p>
          <DetailsList data={settings.waivers?.details} />
          <h3>Acquisition limits</h3>
          <dl className="settings-fields">
            <div>
              <dt>Weekly adds</dt>
              <dd>{limitLabel(settings.transactions?.weekly_add_limit)}</dd>
            </div>
            <div>
              <dt>Season adds</dt>
              <dd>{limitLabel(settings.transactions?.season_add_limit)}</dd>
            </div>
          </dl>
          <DetailsList data={settings.transactions?.details} />
        </section>
      </div>
      {categories.length > 0 && (
        <CategoryPriorities
          key={managedId}
          managedId={managedId}
          categories={categories}
        />
      )}
    </details>
  );
}
