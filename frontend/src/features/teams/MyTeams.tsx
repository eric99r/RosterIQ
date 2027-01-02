import { useEffect, useRef, useState } from "react";
import { getJson } from "../../shared/api";
import { profileRequest as postJson, yahooCallbackResult } from "./profileApi";
import { YahooPanel, YahooAttribution } from "./YahooConnection";
import { EspnPanel } from "./EspnConnection";
import { LeagueAvailability } from "./LeagueAvailability";
import HistoricalScoring from "./HistoricalScoring";
import NbaCategoryStrategy from "./NbaCategoryStrategy";
import SettingsReview from "./SettingsReview";
import AddDropComparison from "./AddDropComparison";
import LeagueTransactions from "./LeagueTransactions";
import TradeSuggestions from "./TradeSuggestions";
import WaiverBoard, { type WaiverBoardHandle } from "./WaiverBoard";
import type { WaiverScenario } from "./matchup/model";
import { readSavedWaivers, saveWaivers } from "./matchup/savedWaivers";
import { Icon, Position } from "../../shared/SportsUI";

import {
  getTeams,
  persistTeam,
  platformName,
  root,
  savedTeam,
  seasonLabel,
  slotLabel,
  teamName,
  type Managed,
  type Platform,
  type Settings,
  type SettingsSource,
} from "./teamSelection";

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
  source?: SettingsSource;
  roster_period?: number | null;
  roster_date?: string | null;
  id: string;
  scope: "team" | "league";
  source_as_of: string;
  applied_at: string;
  roster_count: number;
  entry_count: number;
  unresolved_at_import: number;
}
interface Roster {
  waiver_state?: {
    waiver_position: number | null;
    waiver_budget_used: number | null;
    total_moves: number | null;
    acquisitions?: number | null;
  } | null;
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

const formatTime = (value: string) => new Date(value).toLocaleString();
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

interface SleeperLeague {
  league_id: string;
  name: string;
  size: number;
  status: string | null;
}
interface SleeperTeam {
  roster_id: string;
  user_id: string;
  name: string;
  display_name: string | null;
  relation: string;
}

function SleeperPanel({
  onApplied,
  onClose,
}: {
  onApplied: (id: string) => void;
  onClose: () => void;
}) {
  const [user, setUser] = useState("");
  const [leagueId, setLeagueId] = useState("");
  const [season, setSeason] = useState(new Date().getFullYear());
  const [account, setAccount] = useState<string | null>(null);
  const [leagues, setLeagues] = useState<SleeperLeague[] | null>(null);
  const [league, setLeague] = useState("");
  const [teams, setTeams] = useState<SleeperTeam[] | null>(null);
  const [team, setTeam] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const selected = teams?.find(
    (item) => team === item.roster_id + ":" + item.user_id,
  );
  function reset() {
    setLeagues(null);
    setLeague("");
    setTeams(null);
    setTeam("");
    setPreview(null);
    setError("");
  }
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (error) {
      setError(
        error instanceof Error ? error.message : "Sleeper request failed.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function discover() {
    reset();
    const result = await postJson<{
      account: { user_id: string } | null;
      leagues: SleeperLeague[];
    }>("/sleeper/leagues", {
      user: user.trim() || null,
      league_id: leagueId.trim() || null,
      season,
    });
    setAccount(result.account?.user_id ?? null);
    setLeagues(result.leagues);
    setLeague(result.leagues[0]?.league_id ?? "");
  }
  async function loadTeams() {
    setTeams(null);
    setPreview(null);
    const result = await postJson<SleeperTeam[]>("/sleeper/teams", {
      league_id: league,
      season,
      user_id: account,
    });
    setTeams(result);
    setTeam(result[0] ? result[0].roster_id + ":" + result[0].user_id : "");
  }
  async function sync(apply: boolean) {
    if (!selected) return;
    const data = {
      league_id: league,
      season,
      roster_id: selected.roster_id,
      user_id: selected.user_id,
    };
    if (apply) {
      const result = await postJson<{ managed_team_id: string }>(
        "/sleeper/sync",
        data,
      );
      onApplied(result.managed_team_id);
    } else {
      setPreview(null);
      setPreview(await postJson<Preview>("/sleeper/preview", data));
    }
  }
  return (
    <section className="catalog team-import" aria-label="Connect Sleeper">
      <div className="section-heading">
        <h2>Connect Sleeper NFL</h2>
        <button className="button" disabled={busy} onClick={onClose}>
          Close connection
        </button>
      </div>
      <p className="fine-print">
        Discover your league using Sleeper's public, read-only API. No password
        or API key is needed.
      </p>
      <div className="research-filters">
        <label>
          Sleeper username or user ID
          <input
            value={user}
            disabled={busy}
            onChange={(e) => {
              setUser(e.target.value);
              reset();
            }}
          />
        </label>
        <label>
          League ID (optional)
          <input
            value={leagueId}
            disabled={busy}
            onChange={(e) => {
              setLeagueId(e.target.value);
              reset();
            }}
          />
        </label>
        <label>
          Season
          <input
            type="number"
            min={1900}
            max={2100}
            value={season}
            disabled={busy}
            onChange={(e) => {
              setSeason(Number(e.target.value));
              reset();
            }}
          />
        </label>
        <button
          className="button primary"
          disabled={busy || (!user.trim() && !leagueId.trim())}
          onClick={() => void run(discover)}
        >
          Discover leagues
        </button>
      </div>
      {leagues?.length === 0 && <p>No NFL leagues found for this season.</p>}
      {!!leagues?.length && (
        <div className="research-filters">
          <label>
            League
            <select
              value={league}
              disabled={busy}
              onChange={(e) => {
                setLeague(e.target.value);
                setTeams(null);
                setPreview(null);
              }}
            >
              {leagues.map((item) => (
                <option key={item.league_id} value={item.league_id}>
                  {item.name} · {item.size} teams
                </option>
              ))}
            </select>
          </label>
          <button
            className="button"
            disabled={busy}
            onClick={() => void run(loadTeams)}
          >
            Find managed teams
          </button>
        </div>
      )}
      {teams?.length === 0 && (
        <p>No matching managed teams found in this league.</p>
      )}
      {!!teams?.length && (
        <div className="research-filters">
          <label>
            Managed team
            <select
              value={team}
              disabled={busy}
              onChange={(e) => {
                setTeam(e.target.value);
                setPreview(null);
              }}
            >
              {teams.map((item) => (
                <option
                  key={item.roster_id + ":" + item.user_id}
                  value={item.roster_id + ":" + item.user_id}
                >
                  {item.name} · {item.display_name ?? item.user_id} (
                  {item.relation})
                </option>
              ))}
            </select>
          </label>
          <button
            className="button"
            disabled={busy || !selected}
            onClick={() => void run(() => sync(false))}
          >
            Preview sync
          </button>
        </div>
      )}
      {busy && <p role="status">Reading Sleeper league…</p>}
      {error && (
        <p role="alert" className="import-error">
          {error}
        </p>
      )}
      {preview && (
        <>
          <div className="history-cards">
            <div>
              <span>League rosters</span>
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
          <button
            className="button primary"
            disabled={busy}
            onClick={() => void run(() => sync(true))}
          >
            Connect &amp; sync
          </button>
        </>
      )}
    </section>
  );
}

function RosterPanel({
  team,
  roster,
  onRankPickups,
}: {
  team: Managed;
  roster: Roster;
  onRankPickups?: (priorities: string[]) => void;
}) {
  const version = roster.settings_version ?? team.league.current_settings;
  const latestVersion = team.league.current_settings.version;
  const strategyCategories =
    team.league.sport === "NBA" &&
    version.settings.scoring_format === "categories"
      ? (version.settings.categories ?? [])
      : [];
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
      <SettingsReview
        key={team.id}
        managedId={team.id}
        version={version}
        showPriorities={!strategyCategories.length}
        source={roster.settings_version ? roster.snapshot?.source : undefined}
        newerVersion={
          latestVersion > version.version ? latestVersion : undefined
        }
      />
      {strategyCategories.length > 0 && (
        <NbaCategoryStrategy
          key={`${team.id}-${roster.snapshot?.id ?? version.version}`}
          managedId={team.id}
          snapshotId={roster.snapshot?.id}
          categories={strategyCategories}
          entries={roster.entries}
          slots={version.settings.roster_slots}
          onRankPickups={onRankPickups}
        />
      )}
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
              <span>
                {roster.snapshot.source && roster.snapshot.source !== "manual"
                  ? platformName[roster.snapshot.source] + " fetched at"
                  : "Source as of"}
              </span>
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
            {roster.snapshot.source && roster.snapshot.source !== "manual"
              ? platformName[roster.snapshot.source] + " sync"
              : "Imported roster"}{" "}
            · settings version {roster.settings_version?.version ?? "unknown"}
          </p>
          {roster.snapshot.roster_date && (
            <p className="fine-print">
              Roster date {roster.snapshot.roster_date}
            </p>
          )}
          {roster.snapshot.roster_period != null && (
            <p className="fine-print">
              ESPN scoring period {roster.snapshot.roster_period}
            </p>
          )}
          {roster.snapshot.source === "yahoo" && <YahooAttribution />}
          {roster.waiver_state && (
            <div className="roster-summary">
              <div>
                <span>Waiver position</span>
                <strong>
                  {roster.waiver_state.waiver_position ?? "Unknown"}
                </strong>
              </div>
              <div>
                <span>Waiver budget used</span>
                <strong>
                  {roster.waiver_state.waiver_budget_used ?? "Unknown"}
                </strong>
              </div>
              {roster.snapshot.source === "espn" ? (
                <div>
                  <span>Player additions</span>
                  <strong>
                    {roster.waiver_state.acquisitions ?? "Unknown"}
                  </strong>
                </div>
              ) : (
                <div>
                  <span>Total moves</span>
                  <strong>
                    {roster.waiver_state.total_moves ?? "Unknown"}
                  </strong>
                </div>
              )}
            </div>
          )}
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
  const [yahooResult] = useState(yahooCallbackResult);
  const [panel, setPanel] = useState<Platform | "manual" | null>(() =>
    yahooResult ? "yahoo" : null,
  );
  const [syncBusy, setSyncBusy] = useState(false);
  const [syncError, setSyncError] = useState<{
    teamId: string;
    message: string;
  } | null>(null);
  const [listError, setListError] = useState(false);
  const [roster, setRoster] = useState<Roster | null>(null);
  const [rosterError, setRosterError] = useState("");
  const [waiverScenarios, setWaiverScenarios] = useState<WaiverScenario[]>([]);
  const [waiverSaveError, setWaiverSaveError] = useState(false);
  const waiverBoard = useRef<WaiverBoardHandle>(null);
  const current = teams?.find((team) => team.id === active);
  const leagueCategories = roster?.settings_version?.settings.categories ?? [];
  const categoryKeys =
    current?.league.sport === "NBA" &&
    roster?.settings_version?.settings.scoring_format === "categories"
      ? leagueCategories.map(({ key }) => key)
      : [];
  const waiverReady =
    roster?.freshness === "fresh" &&
    roster.ownership_coverage === "complete_league";
  useEffect(() => {
    if (yahooResult) {
      const url = new URL(window.location.href);
      url.searchParams.delete("yahoo");
      window.history.replaceState(null, "", url);
    }
  }, [yahooResult]);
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
    setWaiverScenarios([]);
    setWaiverSaveError(false);
    if (activeId)
      getJson<Roster>(
        `${root}/managed-teams/${activeId}/roster`,
        controller.signal,
      )
        .then((data) => {
          if (controller.signal.aborted) return;
          if (data.snapshot) {
            setWaiverScenarios(readSavedWaivers(activeId, data.snapshot.id));
          }
          setRoster(data);
        })
        .catch(() => {
          if (!controller.signal.aborted) setRosterError(activeId);
        });
    return () => controller.abort();
  }, [activeId, revision]);
  function updateWaivers(scenarios: WaiverScenario[]) {
    if (!roster?.snapshot) return;
    setWaiverScenarios(scenarios);
    try {
      saveWaivers(roster.managed_team_id, roster.snapshot.id, scenarios);
      setWaiverSaveError(false);
    } catch {
      setWaiverSaveError(true);
    }
  }
  function applied(id: string, keepOpen = false) {
    if (!keepOpen) setPanel(null);
    setActive(id);
    setRevision((value) => value + 1);
  }
  async function refreshProvider(provider: Platform) {
    if (!current) return;
    setSyncBusy(true);
    setSyncError(null);
    try {
      await postJson(`/${provider}/managed-teams/${current.id}/sync`, {});
    } catch (error) {
      setSyncError({
        teamId: current.id,
        message: error instanceof Error ? error.message : "Roster sync failed.",
      });
    } finally {
      setSyncBusy(false);
      setRevision((value) => value + 1);
    }
  }
  const source =
    roster?.managed_team_id === activeId ? roster?.snapshot?.source : null;
  const syncProvider = source && source !== "manual" ? source : null;
  function togglePanel(value: Platform | "manual") {
    setPanel((previous) => (previous === value ? null : value));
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
          {(["sleeper", "yahoo", "espn"] as const).map((provider) => (
            <button
              key={provider}
              className="button"
              aria-expanded={panel === provider}
              onClick={() => togglePanel(provider)}
            >
              Connect {platformName[provider]}
            </button>
          ))}
          {syncProvider && (
            <button
              className="button primary"
              disabled={syncBusy}
              onClick={() => void refreshProvider(syncProvider)}
            >
              {syncBusy ? "Syncing…" : "Sync " + platformName[syncProvider]}
            </button>
          )}
          <button
            className="button primary"
            aria-expanded={panel === "manual"}
            onClick={() => togglePanel("manual")}
          >
            Import roster
          </button>
        </div>
      </div>
      {syncError && syncError.teamId === activeId && (
        <p role="alert" className="import-error">
          {syncError.message}
        </p>
      )}
      {panel === "yahoo" && (
        <YahooPanel
          onApplied={applied}
          onClose={() => setPanel(null)}
          callbackResult={yahooResult}
        />
      )}
      {panel === "sleeper" && (
        <SleeperPanel onApplied={applied} onClose={() => setPanel(null)} />
      )}
      {panel === "espn" && (
        <EspnPanel
          onApplied={(id) => applied(id, true)}
          onClose={() => setPanel(null)}
        />
      )}
      {panel === "manual" && (
        <ImportPanel onApplied={applied} onClose={() => setPanel(null)} />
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
          <button className="button primary" onClick={() => setPanel("manual")}>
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
              <>
                {roster.snapshot && categoryKeys.length > 0 && (
                  <button
                    className="button"
                    type="button"
                    onClick={() => {
                      const planner = document.getElementById(
                        "nba-matchup-planner",
                      );
                      planner?.focus({ preventScroll: true });
                      planner?.scrollIntoView({ block: "start" });
                    }}
                  >
                    Go to matchup planner
                  </button>
                )}
                {roster.snapshot && categoryKeys.length > 0 && (
                  <WaiverBoard
                    ref={waiverBoard}
                    key={`waivers-${current.id}-${roster.snapshot.id}`}
                    managedId={current.id}
                    snapshotId={roster.snapshot.id}
                    categoryKeys={categoryKeys}
                    onPlan={(scenario) => {
                      updateWaivers([
                        scenario,
                        ...waiverScenarios
                          .filter(
                            (item) =>
                              item.pickup.asset_id !==
                                scenario.pickup.asset_id ||
                              item.dropId !== scenario.dropId,
                          )
                          .slice(0, 1),
                      ]);
                      const planner = document.getElementById(
                        "nba-matchup-planner",
                      );
                      planner?.focus({ preventScroll: true });
                      planner?.scrollIntoView({ block: "start" });
                    }}
                    ready={waiverReady}
                  />
                )}
                <RosterPanel
                  team={current}
                  roster={roster}
                  onRankPickups={
                    roster.snapshot && waiverReady
                      ? (priorities) => waiverBoard.current?.rank(priorities)
                      : undefined
                  }
                />
                {roster.snapshot && (
                  <HistoricalScoring
                    key={roster.snapshot.id}
                    managedId={current.id}
                    snapshotId={roster.snapshot.id}
                    players={roster.entries}
                  />
                )}
                {roster.snapshot && (
                  <AddDropComparison
                    key={`add-drop-${current.id}-${roster.snapshot.id}`}
                    team={current}
                    snapshotId={roster.snapshot.id}
                    roster={roster.entries}
                    categoryKeys={categoryKeys}
                    waiverScenarios={waiverScenarios}
                    onClearWaivers={() => updateWaivers([])}
                    waiverSaveError={waiverSaveError}
                    waiverTargeting={
                      waiverReady && categoryKeys.length
                        ? {
                            leagueCategories,
                            rank: (priorities) =>
                              waiverBoard.current?.rank(priorities, "matchup"),
                          }
                        : undefined
                    }
                  />
                )}
                {roster.snapshot && categoryKeys.length > 0 && (
                  <TradeSuggestions
                    key={`trades-${current.id}-${roster.snapshot.id}`}
                    managedId={current.id}
                    snapshotId={roster.snapshot.id}
                    platform={current.league.platform}
                    categoryKeys={categoryKeys}
                  />
                )}
                {(roster.snapshot?.source === "yahoo" ||
                  roster.snapshot?.source === "espn") && (
                  <LeagueAvailability
                    key={current.id}
                    managedId={current.id}
                    provider={roster.snapshot.source}
                  />
                )}
                {(roster.snapshot?.source === "sleeper" ||
                  roster.snapshot?.source === "espn" ||
                  roster.snapshot?.source === "yahoo") && (
                  <LeagueTransactions
                    key={`${current.id}-${roster.snapshot.source}`}
                    managedId={current.id}
                    provider={roster.snapshot.source}
                  />
                )}
              </>
            ) : (
              <p role="status">Loading roster…</p>
            ))}
        </>
      )}
    </section>
  );
}
