"""Historical profile scoring reads a snapshot's immutable settings version."""

from sqlalchemy import select

from app.identities.models import AssetType, FantasyAsset, ProviderIdentity
from app.identities.statistics import statistical_ids, unique_statistical_id
from app.nba.models import NbaLog
from app.nfl.models import DefenseLog, NflGame, NflLog
from app.players.models import Sport
from app.profiles.historical import rules as scoring
from app.profiles.models import FantasyTeam, LeagueSeason, LeagueSettingsVersion, ManagedTeam
from app.profiles.roster_models import RosterSnapshot
from app.profiles.roster_service import current_snapshot
from app.profiles.service import InvalidProfile, ProfileNotFound, require, settings_view


def historical_rows(session, sport, asset_type, key, season, phase, date_from, date_to):
    if sport == Sport.NBA:
        query = select(NbaLog, NbaLog.gameday).where(NbaLog.espn_id == key)
        model, game_date = NbaLog, NbaLog.gameday
    else:
        model = DefenseLog if asset_type == AssetType.TEAM_DEFENSE else NflLog
        source_id = model.team if model is DefenseLog else model.gsis_id
        game_date = NflGame.gameday
        query = select(model, game_date).join(NflGame, model.game_id == NflGame.game_id)
        query = query.where(
            source_id == key, NflGame.home_score.is_not(None), NflGame.away_score.is_not(None)
        )
    query = query.where(model.season == season, model.season_type == phase)
    if date_from is not None:
        query = query.where(game_date >= date_from)
    if date_to is not None:
        query = query.where(game_date <= date_to)
    rows, excluded = [], 0
    for log, played_on in session.execute(query.order_by(game_date.desc(), model.game_id)):
        if sport == Sport.NBA and log.did_not_play is not False:
            excluded += 1
            continue
        game = {
            "game_id": log.game_id,
            "gameday": played_on,
            "week": getattr(log, "week", None),
            "opponent": log.opponent,
            "team": log.team,
        }
        rows.append((game, log.stats))
    return rows, excluded


def asset_history(session, asset, season, phase, date_from, date_to):
    ids = session.scalars(
        select(ProviderIdentity.id).where(
            ProviderIdentity.asset_id == asset.id,
            ProviderIdentity.provenance != "players API",
        )
    ).all()
    keys = statistical_ids(session, asset.sport, asset.asset_type, asset.id, ids)
    key = unique_statistical_id(keys)
    rows, excluded = (
        historical_rows(
            session,
            asset.sport,
            asset.asset_type,
            key,
            season,
            phase,
            date_from,
            date_to,
        )
        if key is not None
        else ([], 0)
    )
    return rows, excluded, keys


def evaluate(rows, settings, asset, source, keys):
    if settings.scoring_format == "points":
        result = scoring.points_result(rows, settings, asset.sport, asset.asset_type, source)
    elif settings.scoring_format in ("categories", "rotisserie"):
        result = scoring.category_result(rows, settings, asset.sport, source)
    else:
        result = {
            "games": [],
            "categories": [],
            "issues": ["Scoring format was not provided"],
            "complete_games": None,
            "points_total": None,
            "points_average": None,
        }
    if not rows:
        if unique_statistical_id(keys) is None:
            reason = (
                "Ambiguous statistical identity" if keys else "No verified statistical identity"
            )
        else:
            reason = "No eligible historical games in the selected window"
        result["issues"].append(reason)
        status = "unavailable"
    elif (
        result["issues"]
        or (settings.scoring_format == "points" and result["complete_games"] != len(rows))
        or any(item["games_observed"] != len(rows) for item in result["categories"])
    ):
        status = "incomplete"
    else:
        status = "available"
    return {**result, "status": status}


def historical_scoring(session, managed_id, asset_id, snapshot_id, phase, date_from, date_to):
    if date_from is not None and date_to is not None and date_from > date_to:
        raise InvalidProfile("Start date must be on or before end date")
    managed = require(session, ManagedTeam, managed_id)
    team = require(session, FantasyTeam, managed.team_id)
    league = require(session, LeagueSeason, team.league_season_id)
    asset = require(session, FantasyAsset, asset_id)
    if asset.sport != league.sport:
        raise InvalidProfile("Player sport must match the league")
    if snapshot_id is None:
        snapshot = current_snapshot(session, managed_id)
    else:
        snapshot = session.scalar(
            select(RosterSnapshot).where(
                RosterSnapshot.id == snapshot_id,
                RosterSnapshot.managed_team_id == managed_id,
            )
        )
    if snapshot is None:
        raise ProfileNotFound("Roster snapshot not found")
    version = settings_view(require(session, LeagueSettingsVersion, snapshot.settings_version_id))
    rows, excluded, keys = asset_history(session, asset, league.season, phase, date_from, date_to)
    return {
        **evaluate(rows, version.settings, asset, snapshot.source, keys),
        "managed_team_id": managed.id,
        "snapshot_id": snapshot.id,
        "asset_id": asset.id,
        "player_name": asset.name,
        "sport": league.sport,
        "season": league.season,
        "season_type": phase,
        "date_from": date_from,
        "date_to": date_to,
        "settings_version_id": version.id,
        "settings_version": version.version,
        "scoring_source": snapshot.source,
        "scoring_format": version.settings.scoring_format,
        "games_observed": len(rows),
        "nba_games_excluded": excluded,
    }
