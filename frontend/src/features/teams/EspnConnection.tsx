import { useEffect, useState } from "react";
import { profileRequest } from "./profileApi";

type Mode = "public" | "private";
interface TeamChoice {
  team_id: string;
  name: string;
}
interface LeagueChoice {
  league_id: string;
  team_id: string;
  name: string;
  league_name: string;
  season: number;
  size: number | null;
  access: "available" | "authentication_required" | "unavailable";
  error: string | null;
}
interface Teams {
  league_name: string;
  size: number;
  season: number;
  teams: TeamChoice[];
}
interface Preview {
  teams: number;
  entries: number;
  unresolved: number;
  missing_settings: string[];
  roster_period: number | null;
}
const choiceKey = (choice: LeagueChoice) =>
  choice.league_id + ":" + choice.team_id;

export function EspnPanel({
  onApplied,
  onClose,
}: {
  onApplied: (id: string) => void;
  onClose: () => void;
}) {
  const [privateReady, setPrivateReady] = useState(false);
  const [mode, setMode] = useState<Mode>("public");
  const [season, setSeason] = useState(() => new Date().getFullYear());
  const [leagueId, setLeagueId] = useState("");
  const [league, setLeague] = useState<Teams | null>(null);
  const [teamId, setTeamId] = useState("");
  const [related, setRelated] = useState<LeagueChoice[] | null>(null);
  const [choiceId, setChoiceId] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const selected = related?.find((choice) => choiceKey(choice) === choiceId);
  const target =
    selected?.access === "available"
      ? {
          league_id: selected.league_id,
          team_id: selected.team_id,
          season: selected.season,
          mode,
        }
      : related
        ? null
        : league && teamId
          ? { league_id: leagueId.trim(), team_id: teamId, season, mode }
          : null;
  const ready = mode === "public" || privateReady;

  useEffect(() => {
    let active = true;
    profileRequest<{ private_configured: boolean }>("/espn/status")
      .then((result) => {
        if (active) setPrivateReady(result.private_configured);
      })
      .catch(() => {
        if (active) setError("Could not load ESPN connection configuration.");
      });
    return () => {
      active = false;
    };
  }, []);

  function reset() {
    setLeague(null);
    setTeamId("");
    setRelated(null);
    setChoiceId("");
    setPreview(null);
    setSuccess("");
    setError("");
  }
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "ESPN request failed.");
    } finally {
      setBusy(false);
    }
  }
  async function discoverLeague() {
    reset();
    const result = await profileRequest<Teams>("/espn/teams", {
      league_id: leagueId.trim(),
      season,
      mode,
    });
    setLeague(result);
    setTeamId(result.teams[0]?.team_id ?? "");
  }
  async function discoverAccount() {
    setRelated(null);
    setPreview(null);
    const request =
      mode === "private"
        ? { season, mode }
        : { season, mode, league_id: leagueId.trim(), team_id: teamId };
    const result = await profileRequest<{ teams: LeagueChoice[] }>(
      "/espn/account-teams",
      request,
    );
    setRelated(result.teams);
    const available = result.teams.find((team) => team.access === "available");
    setChoiceId(available ? choiceKey(available) : "");
  }
  async function sync(apply: boolean) {
    if (!target) return;
    if (!apply) {
      setPreview(null);
      setPreview(await profileRequest<Preview>("/espn/preview", target));
      return;
    }
    const result = await profileRequest<{ managed_team_id: string }>(
      "/espn/sync",
      target,
    );
    setPreview(null);
    setSuccess("Roster synced. Select another team to connect it as well.");
    onApplied(result.managed_team_id);
  }
  return (
    <section className="catalog team-import" aria-label="Connect ESPN">
      <div className="section-heading">
        <h2>Connect ESPN NFL</h2>
        <button className="button" disabled={busy} onClick={onClose}>
          Close ESPN connection
        </button>
      </div>
      <div className="research-filters">
        <label>
          ESPN access
          <select
            value={mode}
            disabled={busy}
            onChange={(event) => {
              setMode(event.target.value as Mode);
              reset();
            }}
          >
            <option value="public">Publicly viewable league</option>
            <option value="private">Signed-in account</option>
          </select>
        </label>
        <label>
          NFL season
          <input
            type="number"
            min={1900}
            max={2100}
            value={season}
            disabled={busy}
            onChange={(event) => {
              setSeason(Number(event.target.value));
              reset();
            }}
          />
        </label>
        {mode === "private" && (
          <button
            className="button primary"
            disabled={busy || !privateReady}
            onClick={() => void run(discoverAccount)}
          >
            Find my ESPN teams
          </button>
        )}
      </div>
      {mode === "private" && !privateReady && (
        <p className="coverage-note">
          Sign in to{" "}
          <a
            href="https://fantasy.espn.com/football/"
            target="_blank"
            rel="noreferrer"
          >
            ESPN Fantasy
          </a>{" "}
          and configure your ESPN session cookies in the backend .env. Restart
          the API to enable account discovery.
        </p>
      )}
      {mode === "public" && (
        <p className="fine-print">
          Select your own team from a publicly viewable league to find your
          related ESPN leagues.
        </p>
      )}
      <div className="research-filters">
        <label>
          ESPN league ID
          <input
            inputMode="numeric"
            value={leagueId}
            disabled={busy}
            onChange={(event) => {
              setLeagueId(event.target.value);
              reset();
            }}
          />
        </label>
        <button
          className="button"
          disabled={busy || !ready || !/^[1-9][0-9]*$/.test(leagueId.trim())}
          onClick={() => void run(discoverLeague)}
        >
          Find ESPN league
        </button>
      </div>
      {league && (
        <>
          <p className="fine-print">
            {league.league_name} · {league.size} teams
          </p>
          {league.teams.length ? (
            <div className="research-filters">
              <label>
                ESPN managed team
                <select
                  value={teamId}
                  disabled={busy}
                  onChange={(event) => {
                    setTeamId(event.target.value);
                    setRelated(null);
                    setPreview(null);
                    setSuccess("");
                  }}
                >
                  {league.teams.map((team) => (
                    <option key={team.team_id} value={team.team_id}>
                      {team.name}
                    </option>
                  ))}
                </select>
              </label>
              {mode === "public" && (
                <button
                  className="button"
                  disabled={busy || !teamId}
                  onClick={() => void run(discoverAccount)}
                >
                  Find my other ESPN leagues
                </button>
              )}
            </div>
          ) : (
            <p>No matching managed teams found.</p>
          )}
        </>
      )}
      {related && (
        <>
          <h3>ESPN teams found</h3>
          {related.length ? (
            <div className="research-filters">
              <label>
                Account team
                <select
                  value={choiceId}
                  disabled={busy}
                  onChange={(event) => {
                    setChoiceId(event.target.value);
                    setPreview(null);
                    setSuccess("");
                  }}
                >
                  {!choiceId && (
                    <option value="">No available team selected</option>
                  )}
                  {related.map((choice) => (
                    <option
                      key={choiceKey(choice)}
                      value={choiceKey(choice)}
                      disabled={choice.access !== "available"}
                    >
                      {choice.name} · {choice.league_name}
                      {choice.access === "authentication_required"
                        ? " · Sign-in required"
                        : choice.access === "unavailable"
                          ? " · Unavailable"
                          : ""}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          ) : (
            <p>No ESPN NFL fantasy teams found for this season.</p>
          )}
          {related
            .filter((choice) => choice.access !== "available")
            .map((choice) => (
              <p key={choiceKey(choice)} className="coverage-note">
                {choice.name} · {choice.league_name} —{" "}
                {choice.error ?? "League unavailable"}
              </p>
            ))}
        </>
      )}
      {target && (
        <button
          className="button"
          disabled={busy}
          onClick={() => void run(() => sync(false))}
        >
          Preview ESPN roster
        </button>
      )}
      {preview && (
        <>
          {preview.roster_period != null && (
            <p className="fine-print">
              ESPN scoring period {preview.roster_period}
            </p>
          )}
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
            disabled={busy || !target}
            onClick={() => void run(() => sync(true))}
          >
            Connect &amp; sync ESPN
          </button>
        </>
      )}
      {busy && <p role="status">Reading ESPN league…</p>}
      {success && <p role="status">{success}</p>}
      {error && (
        <p role="alert" className="import-error">
          {error}
        </p>
      )}
    </section>
  );
}
