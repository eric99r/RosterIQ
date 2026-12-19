"""Current-season nflverse roster evidence via exact Sleeper IDs."""

from sqlalchemy import select

from app.nfl.provider import download, rows
from app.players.models import Player, Sport


def fetch_roster(season):
    raw = download(
        f"https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_{season}.csv"
    )
    return rows(raw, {"season", "week", "sleeper_id", "gsis_id", "status", "team"})


def attach_roster(session, roster, sleeper, season, fetched_at):
    groups = {}
    for row in roster:
        if int(row["season"]) != season:
            raise ValueError("Unexpected roster season")
        if row["sleeper_id"]:
            groups.setdefault(row["sleeper_id"], []).append(row)
    for player in session.scalars(
        select(Player).where(Player.provider == "sleeper:nfl", Player.sport == Sport.NFL)
    ):
        candidates = groups.get(player.provider_player_id, [])
        if not candidates:
            player.nflverse_roster = None
            continue
        source = sleeper.get(player.provider_player_id, {})
        latest_week = max(int(row["week"]) for row in candidates)
        latest = [row for row in candidates if int(row["week"]) == latest_week]
        keys = {(r["status"], r["team"], r["gsis_id"]) for r in latest}
        status, team, gsis = sorted(keys)[0]
        conflict = len(keys) != 1 or bool(
            source.get("gsis_id") and gsis and source["gsis_id"] != gsis
        )
        player.nflverse_roster = {
            "provider": "nflverse:rosters",
            "season": season,
            "week": latest_week,
            "status": status,
            "team": team,
            "gsis_id": gsis,
            "conflict": conflict,
            "fetched_at": fetched_at.isoformat(),
        }
    session.flush()
