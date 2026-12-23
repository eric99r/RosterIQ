import { useEffect, useState } from "react";
import { getJson } from "./api";
import { Icon, Position } from "./SportsUI";

const root = "/api/v1/profiles";
const key = "rosteriq.activeManagedTeam";
type Platform = "yahoo" | "espn" | "sleeper";
const platformName: Record<Platform, string> = {
  yahoo: "Yahoo",
  espn: "ESPN",
  sleeper: "Sleeper",
};
interface Settings {
  version: number;
  configuration_complete: boolean;
  missing_settings: string[];
  settings: {
    league_size: number | null;
    scoring_format: string | null;
    roster_slots:
      | {
          slot: string;
          kind: string;
          count: number;
          eligible_positions: string[] | null;
        }[]
      | null;
  };
}
interface Managed {
  id: string;
  account: { platform: Platform; display_name: string | null };
  team: { name: string | null; external_team_id: string };
  league: {
    name: string | null;
    platform: Platform;
    sport: "NFL" | "NBA";
    season: number;
    current_settings: Settings;
  };
}
interface Preview {
  scope: "team" | "league";
  source_as_of: string;
  teams: number;
  entries: number;
  unresolved: number;
  missing_settings: string[];
  replayed: boolean;
  rows: {
    external_team_id: string;
    row: number;
    provider_player_id: string;
    name: string;
    slot: string;
    slot_kind: string;
    slot_index: number;
    resolution: "resolved" | "unresolved";
  }[];
}
interface Snapshot {
  id: string;
  scope: "team" | "league";
  source_as_of: string;
  applied_at: string;
  roster_count: number;
  entry_count: number;
  unresolved_at_import: number;
}
interface Roster {
  managed_team_id: string;
  snapshot: Snapshot | null;
  settings_version: Settings | null;
  freshness: "fresh" | "stale" | "unknown";
  ownership_coverage: "team_only" | "complete_league" | "unknown";
  latest_attempt: {
    status: "succeeded" | "failed";
    ended_at: string;
    error_summary: string | null;
    replayed: boolean;
  } | null;
  entries: {
    id: string;
    name: string;
    asset_type: "ATHLETE" | "TEAM_DEFENSE";
    canonical_id: string | null;
    slot: string;
    slot_kind: string;
    slot_index: number;
    eligible_positions: string[] | null;
    status: string | null;
  }[];
}

async function postJson<T>(path: string, data: unknown): Promise<T> {
  const response = await fetch(root + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    if (Array.isArray(detail)) {
      const errors = detail.map((error: { loc?: string[]; msg?: string }) =>
        [error.loc?.filter((part) => part !== "body").join("."), error.msg]
          .filter(Boolean)
          .join(" — "),
      );
      throw new Error(errors.join("\n"));
    }
    throw new Error(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status})`,
    );
  }
  return response.json() as Promise<T>;
}

function savedTeam() {
  try {
    return localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}
function persistTeam(id: string) {
  try {
    if (id) localStorage.setItem(key, id);
    else localStorage.removeItem(key);
  } catch {
    // Selection remains usable when browser storage is unavailable.
  }
}
async function getTeams(signal: AbortSignal) {
  const items: Managed[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await getJson<{ items: Managed[]; total: number }>(
      `${root}/managed-teams?limit=100&offset=${offset}`,
      signal,
    );
    items.push(...page.items);
    if (items.length >= page.total || page.items.length < 100) return items;
  }
}
const formatTime = (value: string) => new Date(value).toLocaleString();
const teamName = (team: Managed) =>
  team.team.name || team.team.external_team_id;
const seasonLabel = (team: Managed) =>
  team.league.sport === "NBA"
    ? `${team.league.season}–${String(team.league.season + 1).slice(-2)}`
    : String(team.league.season);
const slotLabel: Record<string, string> = {
  starter: "Starter",
  bench: "Bench",
  injured: "IR",
  taxi: "Taxi",
  other: "Other",
};

function ImportPanel({
  onApplied,
  onClose,
}: {
  onApplied: (id: string) => void;
  onClose: () => void;
}) {
  const [document, setDocument] = useState<unknown>(null);
  const [filename, setFilename] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [example, setExample] = useState<Platform>("yahoo");

  async function inspect(fileName: string, load: () => Promise<unknown>) {
    setBusy(true);
    setPreview(null);
    setDocument(null);
    setFilename(fileName);
    setError("");
    try {
      const input = await load();
      const result = await postJson<Preview>("/roster-imports/preview", input);
      setDocument(input);
      setPreview(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not preview roster.");
    } finally {
      setBusy(false);
    }
  }
  async function apply() {
    if (!preview || document === null) return;
    setError("");
    setBusy(true);
    try {
      const result = await postJson<{ managed_team_id: string }>(
        "/roster-imports/apply",
        document,
      );
      onApplied(result.managed_team_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not apply roster.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="catalog team-import" aria-label="Import fantasy roster">
      <div className="section-heading">
        <h2>Import roster</h2>
        <button className="button" disabled={busy} onClick={onClose}>
          Close import
        </button>
      </div>
      <p className="fine-print">
        Choose a version 1 roster JSON file. Preview checks coverage and player
        identity links before saving.
      </p>
      <div className="research-filters">
        <label>
          Roster JSON file
          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file)
                void inspect(file.name, async () => {
                  if (file.size > 5 * 1024 * 1024)
                    throw Error("Roster file exceeds 5 MiB.");
                  return JSON.parse(await file.text()) as unknown;
                });
              e.target.value = "";
            }}
          />
        </label>
        <label>
          Demo roster
          <select
            value={example}
            disabled={busy}
            onChange={(e) => setExample(e.target.value as Platform)}
          >
            <option value="yahoo">Yahoo NBA · 10 teams</option>
            <option value="espn">ESPN NFL · 12 teams</option>
            <option value="sleeper">Sleeper NFL · 10 teams</option>
          </select>
        </label>
        <button
          className="button"
          disabled={busy}
          onClick={() =>
            void inspect(`Demo ${platformName[example]}`, () =>
              getJson<unknown>(`/examples/roster-${example}.json`),
            )
          }
        >
          Preview demo
        </button>
        <a
          className="button"
          href={`/examples/roster-${example}.json`}
          download
        >
          Download example
        </a>
      </div>
      {busy && <p role="status">Processing {filename}…</p>}
      {error && (
        <div role="alert" className="import-error">
          {error}
        </div>
      )}
      {preview && (
        <>
          <div className="section-heading">
            <div>
              <h3>{filename}</h3>
              <p className="fine-print">
                {formatTime(preview.source_as_of)} ·{" "}
                {preview.scope === "league" ? "League-wide" : "Team-only"}{" "}
                coverage
              </p>
            </div>
            <button
              className="button primary"
              disabled={busy}
              onClick={() => void apply()}
            >
              {preview.replayed ? "Apply existing snapshot" : "Apply roster"}
            </button>
          </div>
          <div className="history-cards">
            <div>
              <span>Teams</span>
              <strong>{preview.teams}</strong>
            </div>
            <div>
              <span>Roster entries</span>
              <strong>{preview.entries}</strong>
            </div>
            <div>
              <span>Unresolved</span>
              <strong>{preview.unresolved}</strong>
            </div>
            <div>
              <span>Settings gaps</span>
              <strong>{preview.missing_settings.length}</strong>
            </div>
          </div>
          <div className="table-scroll">
            <table className="research-table">
              <caption className="sr-only">Roster import preview</caption>
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Player</th>
                  <th>Slot</th>
                  <th>Link</th>
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((row) => (
                  <tr key={`${row.external_team_id}:${row.row}`}>
                    <td>{row.external_team_id}</td>
                    <td>{row.name}</td>
                    <td>
                      {row.slot} · {slotLabel[row.slot_kind]}
                    </td>
                    <td>
                      {row.resolution === "resolved" ? "Matched" : "Unresolved"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function SettingsPanel({ settings }: { settings: Settings }) {
  return (
    <details className="explanation team-settings">
      <summary>
        League settings · version {settings.version} ·{" "}
        {settings.configuration_complete ? "Complete" : "Incomplete"}
      </summary>
      {settings.missing_settings.length > 0 && (
        <>
          <h3>Missing settings</h3>
          <ul>
            {settings.missing_settings.map((name) => (
              <li key={name}>
                {name.replaceAll("_", " ").replaceAll(".", " / ")}
              </li>
            ))}
          </ul>
        </>
      )}
      <p>
        {settings.settings.league_size ?? "Unknown"} teams ·{" "}
        {settings.settings.scoring_format ?? "Scoring format unknown"}
      </p>
      <h3>Roster slots</h3>
      {settings.settings.roster_slots?.length ? (
        <ul>
          {settings.settings.roster_slots.map((slot) => (
            <li key={slot.kind + slot.slot}>
              {slot.count} × {slot.slot} · {slotLabel[slot.kind]} ·{" "}
              {slot.eligible_positions === null
                ? "Eligibility unknown"
                : slot.eligible_positions.join("/") || "Unrestricted"}
            </li>
          ))}
        </ul>
      ) : (
        <p>Roster configuration unavailable.</p>
      )}
    </details>
  );
}

function RosterPanel({ team, roster }: { team: Managed; roster: Roster }) {
  return (
    <section className="catalog team-roster" aria-label="Imported roster">
      <div className="section-heading">
        <div>
          <h2>{teamName(team)}</h2>
          <p className="fine-print">
            {team.league.name ?? "Unnamed league"} ·{" "}
            {platformName[team.league.platform]} · {team.league.sport}{" "}
            {seasonLabel(team)}
          </p>
        </div>
        {roster.snapshot && (
          <span className={`roster-freshness ${roster.freshness}`}>
            {roster.freshness === "fresh"
              ? "Fresh snapshot"
              : roster.freshness === "stale"
                ? "Stale snapshot"
                : "Freshness unknown"}
          </span>
        )}
      </div>
      <SettingsPanel settings={team.league.current_settings} />
      {roster.latest_attempt?.status === "failed" && (
        <p role="alert" className="coverage-note">
          {roster.latest_attempt.error_summary ?? "Latest import failed"} ·{" "}
          {formatTime(roster.latest_attempt.ended_at)}
        </p>
      )}
      {!roster.snapshot ? (
        <p className="table-state">
          Import needed. No successful roster snapshot is available.
        </p>
      ) : (
        <>
          <div className="roster-summary">
            <div>
              <span>Last successful import</span>
              <strong>{formatTime(roster.snapshot.applied_at)}</strong>
            </div>
            <div>
              <span>Source as of</span>
              <strong>{formatTime(roster.snapshot.source_as_of)}</strong>
            </div>
            <div>
              <span>Coverage</span>
              <strong>
                {roster.ownership_coverage === "complete_league"
                  ? `${roster.snapshot.roster_count} league rosters`
                  : "Your team only"}
              </strong>
            </div>
            <div>
              <span>Unresolved players</span>
              <strong>
                {roster.entries.filter((entry) => !entry.canonical_id).length}
              </strong>
            </div>
          </div>
          {roster.ownership_coverage !== "complete_league" && (
            <p className="coverage-note">
              League-wide ownership is unknown with a team-only snapshot.
            </p>
          )}
          {roster.ownership_coverage === "complete_league" &&
            roster.snapshot.unresolved_at_import > 0 && (
              <p className="coverage-note">
                {roster.snapshot.unresolved_at_import} league-wide entries were
                unresolved at import. Availability requires verified identity
                evidence.
              </p>
            )}
          <p className="fine-print">
            Imported roster · settings version{" "}
            {roster.settings_version?.version ?? "unknown"}
          </p>
          {roster.entries.length === 0 ? (
            <p className="table-state">
              The imported snapshot contains an empty roster.
            </p>
          ) : (
            <div className="table-scroll">
              <table className="research-table team-roster-table">
                <caption className="sr-only">
                  Roster for {teamName(team)}
                </caption>
                <thead>
                  <tr>
                    <th>Player</th>
                    <th>Slot</th>
                    <th>Eligibility</th>
                    <th>Status</th>
                    <th>Identity</th>
                  </tr>
                </thead>
                <tbody>
                  {roster.entries.map((entry) => (
                    <tr key={entry.id}>
                      <td>
                        <div className="player-line">
                          <Position
                            value={
                              entry.asset_type === "TEAM_DEFENSE"
                                ? "D/ST"
                                : entry.eligible_positions?.[0]
                            }
                          />
                          <span>{entry.name}</span>
                        </div>
                      </td>
                      <td>
                        {slotLabel[entry.slot_kind]} · {entry.slot}{" "}
                        {entry.slot_index}
                      </td>
                      <td>
                        {entry.eligible_positions === null
                          ? "Unknown"
                          : entry.eligible_positions.join("/") ||
                            "Unrestricted"}
                      </td>
                      <td>{entry.status ?? "Unknown"}</td>
                      <td>{entry.canonical_id ? "Matched" : "Unresolved"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

export default function MyTeams() {
  const [teams, setTeams] = useState<Managed[] | null>(null);
  const [active, setActive] = useState(savedTeam);
  const [revision, setRevision] = useState(0);
  const [importOpen, setImportOpen] = useState(false);
  const [listError, setListError] = useState(false);
  const [roster, setRoster] = useState<Roster | null>(null);
  const [rosterError, setRosterError] = useState("");
  const current = teams?.find((team) => team.id === active);
  useEffect(() => {
    const controller = new AbortController();
    setListError(false);
    getTeams(controller.signal)
      .then((items) => {
        if (controller.signal.aborted) return;
        setTeams(items);
        setActive((old) =>
          items.some((team) => team.id === old) ? old : (items[0]?.id ?? ""),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) setListError(true);
      });
    return () => controller.abort();
  }, [revision]);
  useEffect(() => {
    if (teams !== null) persistTeam(active);
  }, [active, teams]);
  const activeId = current?.id;
  useEffect(() => {
    const controller = new AbortController();
    setRoster(null);
    setRosterError("");
    if (activeId)
      getJson<Roster>(
        `${root}/managed-teams/${activeId}/roster`,
        controller.signal,
      )
        .then((data) => {
          if (!controller.signal.aborted) setRoster(data);
        })
        .catch(() => {
          if (!controller.signal.aborted) setRosterError(activeId);
        });
    return () => controller.abort();
  }, [activeId, revision]);
  function applied(id: string) {
    setImportOpen(false);
    setActive(id);
    setRevision((value) => value + 1);
  }
  return (
    <section className="my-teams" aria-label="My Teams">
      <div className="page-heading">
        <div>
          <h1>My Teams</h1>
          <p className="discovery-subtitle">
            Your imported fantasy rosters across leagues and platforms.
          </p>
        </div>
        <div className="team-actions">
          <button
            className="button"
            onClick={() => setRevision((value) => value + 1)}
          >
            <Icon name="refresh" /> Reload
          </button>
          <button
            className="button primary"
            aria-expanded={importOpen}
            onClick={() => setImportOpen((value) => !value)}
          >
            Import roster
          </button>
        </div>
      </div>
      {importOpen && (
        <ImportPanel onApplied={applied} onClose={() => setImportOpen(false)} />
      )}
      {listError ? (
        <p role="alert">
          Could not load teams.{" "}
          <button
            className="button"
            onClick={() => setRevision((value) => value + 1)}
          >
            Retry
          </button>
        </p>
      ) : teams === null ? (
        <p role="status">Loading fantasy teams…</p>
      ) : teams.length === 0 ? (
        <section className="catalog team-empty">
          <h2>No managed teams yet</h2>
          <p>Import a roster file or preview a demo to get started.</p>
          <button
            className="button primary"
            onClick={() => setImportOpen(true)}
          >
            Import your first roster
          </button>
        </section>
      ) : (
        <>
          <div className="team-cards" aria-label="Managed teams">
            {teams.map((team) => (
              <button
                className="team-card"
                key={team.id}
                aria-pressed={active === team.id}
                onClick={() => setActive(team.id)}
              >
                <span className="team-platform">
                  <Icon name={team.league.sport === "NBA" ? "nba" : "nfl"} />
                  {platformName[team.league.platform]} · {team.league.sport}
                </span>
                <strong>{teamName(team)}</strong>
                <span>
                  {team.league.name ?? "League"} · {seasonLabel(team)}
                </span>
                <span>
                  {team.league.current_settings.settings.league_size ?? "?"}{" "}
                  teams ·{" "}
                  {team.league.current_settings.configuration_complete
                    ? "Rules complete"
                    : "Settings incomplete"}
                </span>
                {team.account.display_name && (
                  <small>{team.account.display_name}</small>
                )}
              </button>
            ))}
          </div>
          <label className="field team-selector">
            Active fantasy team
            <select
              value={active}
              onChange={(event) => setActive(event.target.value)}
            >
              {teams.map((team) => (
                <option key={team.id} value={team.id}>
                  {teamName(team)} · {platformName[team.league.platform]} ·{" "}
                  {team.league.sport} {seasonLabel(team)}
                </option>
              ))}
            </select>
          </label>
          {current &&
            (rosterError === current.id ? (
              <p role="alert">
                Roster data unavailable.{" "}
                <button
                  className="button"
                  onClick={() => setRevision((value) => value + 1)}
                >
                  Retry roster
                </button>
              </p>
            ) : roster?.managed_team_id === current.id ? (
              <RosterPanel team={current} roster={roster} />
            ) : (
              <p role="status">Loading roster…</p>
            ))}
        </>
      )}
    </section>
  );
}
