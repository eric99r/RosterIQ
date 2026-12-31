import { platformName, seasonLabel, teamName } from "../../teams/teamSelection";
import type { Status, useLeagueResearch } from "./useLeagueResearch";

const labels: Record<Status, string> = {
  owned: "Owned",
  available: "Available",
  waivers: "Waivers",
  unknown: "Unknown",
  stale: "Stale roster",
};

type LeagueResearch = ReturnType<typeof useLeagueResearch>;
type Badge = ReturnType<LeagueResearch["asset"]>;

export function LeagueBadge({ badge }: { badge: Badge }) {
  if (!badge) return null;
  return (
    <small className="league-badge">
      {badge.status === "owned" && badge.evidence?.on_my_team
        ? "On my team"
        : labels[badge.status]}
      {badge.evidence?.eligible_positions?.length
        ? ` · Eligible ${badge.evidence.eligible_positions.join("/")}`
        : ""}
    </small>
  );
}

export function LeagueControls({
  league,
  count,
  visible,
}: {
  league: LeagueResearch;
  count?: number;
  visible?: number;
}) {
  const { context, team } = league;
  return (
    <section className="league-context" aria-label="League research context">
      {!league.enabled ? (
        <button className="button" onClick={league.enable}>
          Use my league
        </button>
      ) : (
        <>
          <div className="league-context-controls">
            <label>
              Active league team
              <select
                value={team?.id ?? ""}
                onChange={(e) => league.select(e.target.value)}
              >
                <option value="">Browse without a league</option>
                {league.choices.map((item) => (
                  <option value={item.id} key={item.id}>
                    {teamName(item)} · {item.league.name || "League"} ·{" "}
                    {platformName[item.league.platform]} · {seasonLabel(item)}
                  </option>
                ))}
              </select>
            </label>
            {context && count !== undefined && (
              <label>
                League availability on this page
                <select
                  value={league.filter}
                  onChange={(e) =>
                    league.setFilter(e.target.value as Status | "")
                  }
                >
                  <option value="">All league statuses</option>
                  {Object.entries(labels).map(([key, label]) => (
                    <option value={key} key={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {context &&
              ["unchecked", "checked", "unavailable"].includes(
                context.provider_status,
              ) && (
                <button className="button" onClick={() => league.check(0)}>
                  Check provider availability
                </button>
              )}
          </div>
          {league.listError && (
            <p role="alert">
              Managed teams are unavailable.{" "}
              <button className="button" onClick={league.retryTeams}>
                Retry teams
              </button>
            </p>
          )}
          {!league.listError && !league.teams && (
            <p role="status">Loading managed teams…</p>
          )}
          {!league.listError && league.teams && !league.choices.length && (
            <p>
              No managed teams for this sport.{" "}
              <a href="#teams">Open My Teams</a>
            </p>
          )}
          {league.seasonMismatch && (
            <p>
              The selected team plays in a different season. Choose a matching
              research season or team.
            </p>
          )}
          {team && !league.seasonMismatch && context === undefined && (
            <p role="status">Loading league context…</p>
          )}
          {context === null && (
            <p role="alert">
              League context is unavailable.{" "}
              <button className="button" onClick={league.reload}>
                Reload league context
              </button>
            </p>
          )}
          {context && (
            <>
              <p className="fine-print">
                {context.coverage === "team_only"
                  ? "Partial snapshot · selected team only"
                  : context.coverage === "complete_league"
                    ? "Complete league snapshot"
                    : "No roster snapshot"}
                {context.observed_at &&
                  ` · ${new Date(context.observed_at).toLocaleString()}`}
                {context.freshness === "stale" && " · Stale"}
                {context.settings_version !== null &&
                  ` · Saved settings v${context.settings_version} · ${context.scoring_format ?? "Unknown scoring format"}`}
                {" · Research uses the scoring shown on the page."}
              </p>
              {!!context.missing_settings.length && (
                <details className="fine-print">
                  <summary>
                    Missing league settings ({context.missing_settings.length})
                  </summary>
                  <ul>
                    {context.missing_settings.map((setting) => (
                      <li key={setting}>{setting.replaceAll("_", " ")}</li>
                    ))}
                  </ul>
                </details>
              )}
              {context.provider_status === "unavailable" && (
                <p role="alert">
                  The provider availability check failed. Saved roster evidence
                  is still shown.
                </p>
              )}
              {context.provider_status === "unsupported" && (
                <p className="fine-print">
                  Sleeper provides roster ownership here. Free-agent and waiver
                  status are unknown.
                </p>
              )}
              {context.provider_status === "needs_snapshot" && (
                <p className="fine-print">
                  A fresh, complete league snapshot is required to check
                  availability. <a href="#teams">Open My Teams</a>
                </p>
              )}
              {context.provider_status === "checked" && (
                <div className="league-context-controls">
                  <p className="fine-print">
                    Provider availability page{" "}
                    {1 + (league.scan?.offset ?? 0) / 25} ·{" "}
                    {context.provider_observed_at &&
                      new Date(context.provider_observed_at).toLocaleString()}
                  </p>
                  {!!league.scan?.offset && (
                    <button
                      className="button"
                      onClick={() =>
                        league.check((league.scan?.offset ?? 25) - 25)
                      }
                    >
                      Previous provider page
                    </button>
                  )}
                  {context.next_offset !== null && (
                    <button
                      className="button"
                      onClick={() => league.check(context.next_offset ?? 0)}
                    >
                      Next provider page
                    </button>
                  )}
                </div>
              )}
              {league.filter && count !== undefined && (
                <p className="fine-print" role="status">
                  {visible} of {count} research results on this page match the
                  league filter.
                </p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
