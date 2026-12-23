"""D/ST import boundary and historical read model. No fantasy scoring assumptions."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from sqlalchemy import delete, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.advanced_metrics import KEYS
from app.core.config import get_settings
from app.core.game_research import LogFilters, bye_week, fixture_context, matches, nfl_status
from app.core.refresh import RefreshBusy, RefreshCooldown, RefreshFailed
from app.identities.models import AssetType
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import create_asset_for_identity, resolve_identity
from app.imports.models import ImportRun, RunStatus
from app.imports.service import fail_run, freshness, start_run, utc
from app.nfl import defense_provider as provider
from app.nfl.aggregation import aggregate, historical_splits
from app.nfl.models import DefenseLog, DefenseUnit, NflGame
from app.players.models import Sport
from app.providers.sleeper import load_catalog

SOURCE, DATASET = "nflverse", "team_defense_stats"
_lock = Lock()


def status(session, season):
    return {
        **freshness(session, source=SOURCE, dataset=DATASET, scope=str(season)),
        "season": season,
        "supported_seasons": list(range(get_settings().nfl_season, 2022, -1)),
        "unavailable": provider.UNAVAILABLE,
    }


def refresh(factory, season):
    if season not in range(2023, get_settings().nfl_season + 1):
        raise ValueError("Unsupported defense season")
    if not _lock.acquire(blocking=False):
        raise RefreshBusy()
    try:
        with factory() as guard:
            # Share the NFL schedule writer lock with athlete refreshes.
            if guard.get_bind().dialect.name == "postgresql" and not guard.scalar(
                text("SELECT pg_try_advisory_xact_lock(73492011)")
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


def _refresh(factory, season):
    run_id = start_run(
        factory, source=SOURCE, dataset=DATASET, scope=str(season), fetch_mode="network"
    )
    try:
        raw, schedule = provider.fetch(season)
        units = provider.catalog(load_catalog(Path(get_settings().sleeper_cache)))
        games, logs = provider.normalize(raw, schedule, season)
        with factory() as session:
            insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
            for team, name in units.items():
                sleeper = resolve_identity(
                    session,
                    IdentityInput(
                        provider="sleeper:nfl",
                        sport=Sport.NFL,
                        provider_player_id=team,
                        source_name=name,
                        asset_type=AssetType.TEAM_DEFENSE,
                        provenance="Sleeper DEF record; verified NFL franchise code",
                    ),
                )
                if sleeper.asset_id is None:
                    sleeper = create_asset_for_identity(
                        session,
                        sleeper.id,
                        reason="Verified Sleeper NFL franchise DEF code",
                    )
                resolve_identity(
                    session,
                    IdentityInput(
                        provider="nflverse:team",
                        sport=Sport.NFL,
                        provider_player_id="LA" if team == "LAR" else team,
                        source_name=name,
                        asset_type=AssetType.TEAM_DEFENSE,
                        provenance="nflverse team code; explicit LA=LAR alias; Sleeper DEF ID",
                    ),
                    trusted_references=(
                        SourceIdentity(
                            provider="sleeper:nfl", sport=Sport.NFL, provider_player_id=team
                        ),
                    ),
                )
                unit = session.get(DefenseUnit, team)
                if unit is None:
                    session.add(DefenseUnit(team=team, asset_id=sleeper.asset_id, name=name))
                elif unit.asset_id != sleeper.asset_id:
                    raise ValueError("Defense canonical identity conflict")
            session.flush()
            for start in range(0, len(games), 100):
                statement = insert(NflGame).values(games[start : start + 100])
                session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[NflGame.game_id],
                        set_={
                            key: getattr(statement.excluded, key)
                            for key in games[0]
                            if key != "game_id"
                        },
                    )
                )
            previous = set(
                session.execute(
                    select(DefenseLog.team, DefenseLog.game_id).where(DefenseLog.season == season)
                )
            )
            if previous - {(log["team"], log["game_id"]) for log in logs}:
                raise ValueError("Incomplete replacement snapshot")
            session.execute(delete(DefenseLog).where(DefenseLog.season == season))
            for start in range(0, len(logs), 100):
                session.execute(insert(DefenseLog).values(logs[start : start + 100]))
            run = session.get(ImportRun, run_id)
            run.status = RunStatus.SUCCEEDED
            run.fetched_at = datetime.now(UTC)
            run.ended_at = run.fetched_at
            run.rows_seen = run.rows_written = len(logs)
            run.rows_skipped = 0
            run.snapshot_sha256 = hashlib.sha256(
                raw + b"\0" + schedule + b"\0" + json.dumps(units, sort_keys=True).encode()
            ).hexdigest()
            session.commit()
        return {
            "run_id": str(run_id),
            "season": season,
            "defenses": len(units),
            "game_logs": len(logs),
        }
    except (KeyboardInterrupt, SystemExit):
        fail_run(factory, run_id, interrupted=True)
        raise
    except Exception:
        fail_run(factory, run_id)
        raise RefreshFailed() from None


def records(session, season, kind, team=None):
    query = (
        select(DefenseLog, NflGame)
        .join(NflGame)
        .where(DefenseLog.season == season, DefenseLog.season_type == kind)
    )
    if team:
        query = query.where(DefenseLog.team == team)
    return session.execute(query).all()


def summaries(
    session, season, kind, window, q, sort, direction, basis="totals", limit=100, offset=0
):
    groups = {}
    for log, game in records(session, season, kind):
        groups.setdefault(log.team, []).append((log, game))
    items = []
    for unit in session.scalars(select(DefenseUnit).order_by(DefenseUnit.team)):
        if q.casefold() not in f"{unit.name} {unit.team}".casefold():
            continue
        selected = window.select(groups.get(unit.team, []))
        items.append(
            {
                "team": unit.team,
                "name": unit.name,
                "asset_id": unit.asset_id,
                "asset_type": "TEAM_DEFENSE",
                **aggregate(selected, window, provider.METRICS, {}, sport="D/ST"),
            }
        )
    field = "averages" if basis == "averages" else "stats"
    if sort in KEYS["D/ST"]:
        known = [row for row in items if row["advanced_metrics"][sort]["value"] is not None]
        missing = [row for row in items if row["advanced_metrics"][sort]["value"] is None]
        known.sort(
            key=lambda row: row["advanced_metrics"][sort]["value"], reverse=direction == "desc"
        )
        items = known + missing
    elif sort != "name":
        known = [row for row in items if row[field][sort] is not None]
        missing = [row for row in items if row[field][sort] is None]
        known.sort(key=lambda row: row[field][sort], reverse=direction == "desc")
        items = known + missing
    else:
        items.sort(key=lambda row: (row["name"], row["team"]), reverse=direction == "desc")
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "season": season,
        "season_type": kind,
        "selection": window.describe(),
        "basis": basis,
        "source_status": status(session, season),
        "unavailable": provider.UNAVAILABLE,
        "denominator": "recorded team games; absent weeks are not zero or DNP",
    }


def game_logs(session, team, season, kind, window, filters=LogFilters()):
    unit = session.get(DefenseUnit, team)
    if unit is None:
        return None
    selected = window.select(
        [
            (log, game)
            for log, game in records(session, season, kind, team)
            if matches(log, nfl_status(game), "recorded", filters)
        ]
    )
    codes = [team, "LA"] if team == "LAR" else [team]
    weeks = session.scalars(
        select(NflGame.week).where(
            NflGame.season == season,
            NflGame.season_type == "REG",
            or_(NflGame.home_team.in_(codes), NflGame.away_team.in_(codes)),
        )
    ).all()
    scheduled = session.scalars(
        select(NflGame)
        .where(
            NflGame.season == season,
            NflGame.season_type == kind,
            or_(NflGame.home_team.in_(codes), NflGame.away_team.in_(codes)),
        )
        .order_by(NflGame.gameday, NflGame.game_id)
    ).all()
    today = datetime.now(UTC).date()
    upcoming = [game for game in scheduled if game.gameday >= today]
    return {
        "name": unit.name,
        "asset_type": "TEAM_DEFENSE",
        "asset_id": unit.asset_id,
        "season": season,
        "season_type": kind,
        "selection": window.describe(),
        "source_status": status(session, season),
        "unavailable": provider.UNAVAILABLE,
        "summary": aggregate(selected, window, provider.METRICS, {}, sport="D/ST"),
        "splits": historical_splits(selected, sport="D/ST", metrics=provider.METRICS, rates={}),
        "total": len(selected),
        "limit": filters.limit,
        "offset": filters.offset,
        "corrections": "Latest snapshot includes corrections. Individual revisions unavailable.",
        "schedule": {
            "regular_season_bye": bye_week(weeks),
            "team": team,
            "team_basis": "verified team defense franchise",
            "coverage": "recorded_schedule" if scheduled else "unavailable",
            "upcoming": fixture_context(scheduled, "NFL", today),
            "total": len(upcoming),
            "items": [
                {
                    "game_id": g.game_id,
                    "gameday": g.gameday,
                    "home_team": g.home_team,
                    "away_team": g.away_team,
                    "status": nfl_status(g),
                }
                for g in upcoming[:10]
            ],
        },
        "items": [
            {
                "game_id": game.game_id,
                "gameday": game.gameday,
                "week": log.week,
                "team": log.team,
                "opponent": log.opponent,
                "home": team == provider.team_code(game.home_team),
                "game_status": nfl_status(game),
                "participation": "recorded",
                "stats": log.stats,
            }
            for log, game in selected[filters.offset : filters.offset + filters.limit]
        ],
    }
