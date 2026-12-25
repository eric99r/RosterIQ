import GameLogExplorer from "../../shared/GameLogExplorer";
import { useEffect, useRef, useState } from "react";
import { getJson, rosterLabel, type Player } from "../../shared/api";

export default function PlayerDetails({
  id,
  onClose,
}: {
  id: string;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [player, setPlayer] = useState<Player | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [link, setLink] = useState<{ player: string | null; status: string }>();
  const [linkError, setLinkError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setLink(undefined);
    setLinkError(false);
    if (player?.id !== id) return;
    getJson<{ player: string | null; status: string }>(
      `/api/v1/players/${encodeURIComponent(id)}/research`,
      controller.signal,
    )
      .then(setLink)
      .catch(() => {
        if (!controller.signal.aborted) setLinkError(true);
      });
    return () => controller.abort();
  }, [id, player]);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setPlayer(null);
    setError(false);
    getJson<Player>(
      `/api/v1/players/${encodeURIComponent(id)}`,
      controller.signal,
    )
      .then(setPlayer)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [id, attempt]);

  return (
    <dialog
      className="game-dialog"
      ref={dialog}
      aria-label="Player details"
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="dialog-content">
        <div className="section-heading">
          <span className="eyebrow">PLAYER PROFILE</span>
          <button
            className="icon-button"
            onClick={onClose}
            aria-label="Close player details"
          >
            ×
          </button>
        </div>
        {error ? (
          <div role="alert">
            <h2>Couldn’t load this player.</h2>
            <p>Please try again.</p>
            <button
              className="button"
              onClick={() => setAttempt((value) => value + 1)}
            >
              Retry details
            </button>
          </div>
        ) : !player ? (
          <p role="status">Loading player details…</p>
        ) : (
          <>
            <h2>{player.name}</h2>
            <p className="profile-subtitle">
              {player.sport} · {player.team || "Team unknown"} ·{" "}
              {player.position === "FB"
                ? "FB · Fullback"
                : player.position || "Position unavailable"}{" "}
              · {rosterLabel(player.roster_status, player.roster_freshness)}
            </p>
            {linkError ? (
              <p role="alert">
                Could not check the player stats link.{" "}
                <button
                  className="button"
                  onClick={() => setAttempt((v) => v + 1)}
                >
                  Retry details
                </button>
              </p>
            ) : link === undefined ? (
              <p role="status">Checking player stats link…</p>
            ) : link.player ? (
              <GameLogExplorer
                embedded
                player={link.player}
                sport={player.sport}
                phase="REG"
              />
            ) : (
              <p className="coverage-note">
                {link.status === "ambiguous"
                  ? "Multiple statistical IDs require identity review."
                  : "No verified game-log ID is linked. The player may have stats under another provider."}{" "}
                <a
                  href={player.sport === "NBA" ? "#nba" : "#nfl"}
                  onClick={onClose}
                >
                  Search {player.sport} research
                </a>
              </p>
            )}
            <details className="explanation">
              <summary>Source and roster evidence</summary>
              <dl className="details-grid">
                <div>
                  <dt>
                    {player.sport === "NBA"
                      ? "Last observed team"
                      : "Catalog team"}
                  </dt>
                  <dd>{player.team || "Not listed"}</dd>
                </div>
                <div>
                  <dt>Roster status</dt>
                  <dd>
                    {rosterLabel(player.roster_status, player.roster_freshness)}
                  </dd>
                </div>
                <div>
                  <dt>Provider roster evidence</dt>
                  <dd>
                    {player.provider_status ?? "Unknown"} · Active{" "}
                    {player.provider_active == null
                      ? "unknown"
                      : String(player.provider_active)}{" "}
                    ·{" "}
                    {player.roster_fetched_at
                      ? new Date(player.roster_fetched_at).toLocaleString()
                      : "Fetch time unknown"}
                    {player.nflverse_roster && (
                      <>
                        <br />
                        nflverse {player.nflverse_roster.season} week{" "}
                        {player.nflverse_roster.week}:{" "}
                        {player.nflverse_roster.status}
                      </>
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Sport</dt>
                  <dd>{player.sport}</dd>
                </div>
                <div>
                  <dt>Provider</dt>
                  <dd>{player.provider}</dd>
                </div>
                <div>
                  <dt>Provider player ID</dt>
                  <dd>{player.provider_player_id}</dd>
                </div>
                <div className="full">
                  <dt>Catalog ID</dt>
                  <dd className="mono">{player.id}</dd>
                </div>
                <div className="full">
                  <dt>Added to catalog</dt>
                  <dd>{new Date(player.created_at).toLocaleString()}</dd>
                </div>
              </dl>
            </details>
          </>
        )}
      </div>
    </dialog>
  );
}
