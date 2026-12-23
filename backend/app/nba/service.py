import hashlib
import logging
from datetime import UTC, datetime
from threading import Lock

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.advanced_metrics import KEYS
from app.core.aggregation import aggregate, historical_splits
from app.core.config import get_settings
from app.core.game_research import LogFilters, matches, nba_participation, schedule_context
from app.core.refresh import RefreshBusy, RefreshCooldown, RefreshFailed
from app.identities.schemas import IdentityInput
from app.identities.service import resolve_identity
from app.imports.models import ImportRun, RunStatus
from app.imports.service import fail_run, freshness, start_run, utc
from app.nba.models import NbaAthlete, NbaGame, NbaLog
from app.nba.positions import fetch_positions, matches_position, save_positions, season_positions
from app.nba.provider import METRICS, RATES, fetch, normalize
from app.nba.schedule import fetch_schedule, normalize_schedule
from app.nba.scoring import fantasy_points
from app.players.discovery import populate_nba_catalog
from app.players.models import Sport

SOURCE = "sportsdataverse"
DATASET = "nba_player_boxscores"
_lock = Lock()


def seasons():
    current = get_settings().nba_season
    return list(range(current, max(2023, current - 3) - 1, -1))


def status(session, season):
    return {
        **freshness(session, source=SOURCE, dataset=DATASET, scope=str(season)),
        "season": season,
        "supported_seasons": seasons(),
        "latest_game_day": session.scalar(
            select(func.max(NbaLog.gameday)).where(NbaLog.season == season)
        ),
    }


def refresh(factory, season):
    if season not in seasons():
        raise ValueError("Unsupported NBA season")
    if not _lock.acquire(blocking=False):
        raise RefreshBusy()
    try:
        with factory() as guard:
            if guard.get_bind().dialect.name == "postgresql" and not guard.scalar(
                text("SELECT pg_try_advisory_xact_lock(73492012)")
            ):
                raise RefreshBusy()
            latest = guard.scalar(
                select(ImportRun)
                .where(
                    ImportRun.source == SOURCE,
                    ImportRun.dataset == DATASET,
                    ImportRun.scope == str(season),
                )
                .order_by(ImportRun.started_at.desc())
                .limit(1)
            )
            if latest and (datetime.now(UTC) - utc(latest.started_at)).total_seconds() < 60:
                raise RefreshCooldown()
            return _refresh(factory, season)
    finally:
        _lock.release()


def validate_replacement(session, season, games, logs):
    """Reject disappearing game coverage while permitting explicit schedule corrections."""
    statuses = {game["game_id"]: game["status"] for game in games}
    previous_finals = set(
        session.scalars(
            select(NbaGame.game_id).where(NbaGame.season == season, NbaGame.status == "final")
        )
    )
    if previous_finals - statuses.keys():
        raise ValueError("NBA schedule lost previously completed games")

    previous_played = set(
        session.scalars(
            select(NbaLog.game_id)
            .where(NbaLog.season == season, NbaLog.did_not_play.is_(False))
            .distinct()
        )
    )
    incoming_played = {log["game_id"] for log in logs if log["did_not_play"] is False}
    withdrawn = {key for key, status in statuses.items() if status in ("cancelled", "postponed")}
    if previous_played - incoming_played - withdrawn:
        raise ValueError("NBA snapshot lost previously played games")


def _refresh(factory, season):
    run_id = start_run(
        factory, source=SOURCE, dataset=DATASET, scope=str(season), fetch_mode="network"
    )
    try:
        raw = fetch(season)
        schedule_raw = fetch_schedule(season)
        games = normalize_schedule(schedule_raw, season)
        fetched_at = datetime.now(UTC)
        athletes, logs, skipped = normalize(raw, season)
        positions = fetch_positions(season)
        with factory() as session:
            validate_replacement(session, season, games, logs)
            insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
            for player, name in athletes.items():
                identity = resolve_identity(
                    session,
                    IdentityInput(
                        provider="espn:nba",
                        sport=Sport.NBA,
                        provider_player_id=player,
                        source_name=name,
                        provenance="SportsDataverse/hoopR ESPN player box scores; exact ESPN ID",
                    ),
                )
                statement = insert(NbaAthlete).values(
                    espn_id=player, identity_id=identity.id, name=name
                )
                session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[NbaAthlete.espn_id], set_={"name": name}
                    )
                )
            session.execute(delete(NbaLog).where(NbaLog.season == season))
            session.execute(delete(NbaGame).where(NbaGame.season == season))
            for start in range(0, len(games), 100):
                session.execute(insert(NbaGame).values(games[start : start + 100]))
            for start in range(0, len(logs), 100):
                session.execute(insert(NbaLog).values(logs[start : start + 100]))
            position_count = save_positions(session, season, athletes, positions)
            populate_nba_catalog(session)
            run = session.get(ImportRun, run_id)
            run.status = RunStatus.SUCCEEDED
            run.fetched_at = fetched_at
            run.snapshot_sha256 = hashlib.sha256(raw + b"\0" + schedule_raw).hexdigest()
            run.rows_seen = len(logs) + skipped
            run.rows_written = len(logs)
            run.rows_skipped = skipped
            run.ended_at = datetime.now(UTC)
            session.commit()
        return {
            "run_id": str(run_id),
            "season": season,
            "players": len(athletes),
            "positions_updated": position_count,
            "game_logs": len(logs),
            "schedule_games": len(games),
        }
    except (KeyboardInterrupt, SystemExit):
        fail_run(factory, run_id, interrupted=True)
        raise
    except Exception as exc:
        logging.getLogger(__name__).warning("NBA refresh failed (%s)", type(exc).__name__)
        fail_run(factory, run_id)
        raise RefreshFailed() from None


def selected(logs, window):
    # Explicit DNP and unknown participation remain in game logs, never in averages.
    played = [(log, log) for log in logs if log.did_not_play is False]
    return window.select(played)


def summaries(session, season, kind, q, position, sort, direction, limit, offset, window, basis):
    query = (
        select(NbaLog, NbaAthlete.name)
        .join(NbaAthlete)
        .where(NbaLog.season == season, NbaLog.season_type == kind)
    )
    if q:
        query = query.where(NbaAthlete.name.icontains(q, autoescape=True))
    groups = {}
    for log, name in session.execute(query):
        groups.setdefault(log.espn_id, {"name": name, "logs": []})["logs"].append(log)
    items = []
    positions = season_positions(session, season)
    for player, group in groups.items():
        records = selected(group["logs"], window)
        if not records or not matches_position(
            positions.get(player, records[0][0].position), position
        ):
            continue
        latest = records[0][0]
        items.append(
            {
                "espn_id": player,
                "name": group["name"],
                "team": latest.team,
                "position": positions.get(player, latest.position),
                "box_position": latest.position,
                **aggregate(records, window, METRICS, RATES, sport="NBA"),
            }
        )
    items.sort(key=lambda item: (item["name"].casefold(), item["espn_id"]))
    field = "averages" if basis == "averages" else "stats"
    if sort in KEYS["NBA"]:
        known = [item for item in items if item["advanced_metrics"][sort]["value"] is not None]
        missing = [item for item in items if item["advanced_metrics"][sort]["value"] is None]
        known.sort(
            key=lambda item: item["advanced_metrics"][sort]["value"], reverse=direction == "desc"
        )
        items = known + missing
    elif sort != "name":
        known = [item for item in items if item[field][sort] is not None]
        missing = [item for item in items if item[field][sort] is None]
        known.sort(key=lambda item: item[field][sort], reverse=direction == "desc")
        items = known + missing
    elif direction == "desc":
        items.reverse()
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
        "selection": window.describe(),
        "season": season,
        "season_type": kind,
        "basis": basis,
        "source": SOURCE,
        "source_status": freshness(session, source=SOURCE, dataset=DATASET, scope=str(season)),
        "denominator": (
            "selected records explicitly marked played; DNP/unknown participation excluded"
        ),
    }


def game_logs(session, player, season, kind, window, filters=LogFilters()):
    athlete = session.get(NbaAthlete, player)
    if athlete is None:
        return None
    logs = session.scalars(
        select(NbaLog).where(
            NbaLog.espn_id == player, NbaLog.season == season, NbaLog.season_type == kind
        )
    ).all()
    games = {
        game.game_id: game
        for game in session.scalars(select(NbaGame).where(NbaGame.season == season))
    }

    def game_status(log):
        return games[log.game_id].status if log.game_id in games else "unknown"

    logs = [log for log in logs if matches(log, game_status(log), nba_participation(log), filters)]
    records = selected(logs, window)
    # Date-bounded full log list includes explicit DNPs. Recent windows show played observations.
    visible = window.select([(log, log) for log in logs]) if window.name == "season" else records
    return {
        "name": athlete.name,
        "espn_id": player,
        "source": SOURCE,
        "season": season,
        "season_type": kind,
        "source_status": freshness(session, source=SOURCE, dataset=DATASET, scope=str(season)),
        "total": len(visible),
        "limit": filters.limit,
        "offset": filters.offset,
        "summary_scope": (
            "all matching selected records before pagination; explicit DNP/unknown excluded"
        ),
        "selection": window.describe(),
        "schedule": schedule_context(
            session, "NBA", player, season, kind, datetime.now(UTC).date()
        ),
        "corrections": (
            "Current corrected snapshot; last successful run identifies the version. "
            "No per-stat revision history."
        ),
        "summary": aggregate(records, window, METRICS, RATES, sport="NBA"),
        "splits": historical_splits(
            records, sport="NBA", metrics=METRICS, rates=RATES, schedules=games
        ),
        "items": [
            {
                **{column.name: getattr(log, column.name) for column in NbaLog.__table__.columns},
                "stats": {
                    **log.stats,
                    "fantasy_points": fantasy_points(log.stats)
                    if log.did_not_play is False
                    else None,
                },
                "game_status": game_status(log),
                "participation": nba_participation(log),
            }
            for log, _ in visible[filters.offset : filters.offset + filters.limit]
        ],
    }
