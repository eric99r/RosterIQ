import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.config import get_settings
from app.identities.models import ProviderIdentity
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import resolve_identity
from app.imports.models import ImportRun, RunStatus
from app.imports.service import fail_run, freshness, start_run, utc
from app.nfl.models import NflAthlete, NflGame, NflLog
from app.nfl.provider import METRICS, fetch_sources, load_espn_crosswalk, normalize
from app.players.models import Player, Sport
from app.providers.sleeper import load_catalog

_refresh_lock = Lock()
COOLDOWN_SECONDS = 60


class RefreshBusy(Exception):
    pass


class RefreshCooldown(Exception):
    pass


class RefreshFailed(Exception):
    pass


def refresh(factory, season: int):
    if not 2023 <= season <= get_settings().nfl_season:
        raise ValueError("Unsupported season")
    if not _refresh_lock.acquire(blocking=False):
        raise RefreshBusy()
    try:
        # PostgreSQL guards multiple workers; transaction close always releases this lock.
        with factory() as guard:
            if guard.get_bind().dialect.name == "postgresql" and not guard.scalar(
                text("SELECT pg_try_advisory_xact_lock(73492011)")
            ):
                raise RefreshBusy()
            latest = guard.scalar(
                select(ImportRun)
                .where(
                    ImportRun.source == "nflverse",
                    ImportRun.dataset == "weekly_stats",
                    ImportRun.scope == str(season),
                )
                .order_by(ImportRun.started_at.desc())
                .limit(1)
            )
            if (
                latest
                and (datetime.now(UTC) - utc(latest.started_at)).total_seconds() < COOLDOWN_SECONDS
            ):
                raise RefreshCooldown()
            return _refresh(factory, season)
    finally:
        _refresh_lock.release()


def _refresh(factory, season: int):
    run_id = start_run(
        factory, source="nflverse", dataset="weekly_stats", scope=str(season), fetch_mode="network"
    )
    try:
        raw, schedule = fetch_sources(season)
        fetched_at = datetime.now(UTC)
        games, athletes, logs, skipped = normalize(raw, schedule, season)
        # Cache the identity catalog for 24h. Stats and schedule always bypass caches.
        catalog = load_catalog(Path(get_settings().sleeper_cache))
        crosswalk = load_espn_crosswalk(
            Path(get_settings().sleeper_cache).with_name("nflverse-players.csv")
        )
        by_gsis: dict[str, list[str]] = {}
        for key, row in catalog.items():
            gsis = (row.get("gsis_id") or "").strip()
            espn_gsis = crosswalk.get(str(row.get("espn_id") or "").strip())
            if gsis and espn_gsis and gsis != espn_gsis:
                continue  # Conflicting source identifiers never establish a link.
            gsis = gsis or espn_gsis
            if gsis and row.get("position") != "DEF":
                by_gsis.setdefault(gsis, []).append(key)
        with factory() as session:
            run = session.get(ImportRun, run_id)
            run.fetched_at = fetched_at
            run.snapshot_sha256 = hashlib.sha256(
                raw + b"\0" + schedule + b"\0" + json.dumps(by_gsis, sort_keys=True).encode()
            ).hexdigest()
            run.rows_seen = len(logs) + skipped
            run.rows_skipped = skipped
            session.commit()
        with factory() as session:
            insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
            established = {
                identity.provider_player_id: identity
                for identity in session.scalars(
                    select(ProviderIdentity).where(
                        ProviderIdentity.provider == "nflverse:gsis",
                        ProviderIdentity.sport == Sport.NFL,
                        ProviderIdentity.asset_id.is_not(None),
                    )
                )
            }
            for gsis, name in athletes.items():
                refs = tuple(
                    SourceIdentity(provider="sleeper:nfl", sport=Sport.NFL, provider_player_id=key)
                    for key in by_gsis.get(gsis, [])
                )
                # Stable, resolved source IDs are authoritative. Crosswalk enrichment
                # may resolve unknown IDs, never reassign an existing canonical link.
                identity = established.get(gsis) or resolve_identity(
                    session,
                    IdentityInput(
                        provider="nflverse:gsis",
                        sport=Sport.NFL,
                        provider_player_id=gsis,
                        source_name=name,
                        provenance="nflverse stats; exact Sleeper GSIS / nflverse ESPN crosswalk",
                    ),
                    trusted_references=refs,
                )
                statement = insert(NflAthlete).values(
                    gsis_id=gsis, identity_id=identity.id, name=name
                )
                session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[NflAthlete.gsis_id], set_={"name": name}
                    )
                )
            for start in range(0, len(games), 200):
                statement = insert(NflGame).values(games[start : start + 200])
                session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[NflGame.game_id],
                        set_={
                            field: getattr(statement.excluded, field)
                            for field in games[0]
                            if field != "game_id"
                        },
                    )
                )
            # A complete season snapshot replaces corrections and removed rows atomically.
            session.execute(delete(NflLog).where(NflLog.season == season))
            for start in range(0, len(logs), 200):
                session.execute(insert(NflLog).values(logs[start : start + 200]))
            run = session.get(ImportRun, run_id)
            run.status = RunStatus.SUCCEEDED
            run.rows_written = len(logs)
            run.ended_at = datetime.now(UTC)
            session.commit()
        return {
            "run_id": str(run_id),
            "season": season,
            "players": len(athletes),
            "game_logs": len(logs),
            "games": len(games),
            "excluded_rows": skipped,
        }
    except (KeyboardInterrupt, SystemExit):
        fail_run(factory, run_id, interrupted=True)
        raise
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "NFL refresh %s failed (%s)", run_id, type(exc).__name__
        )
        fail_run(factory, run_id)
        raise RefreshFailed("Refresh failed; previous data retained") from None


def status(session, season: int):
    return {
        **freshness(session, source="nflverse", dataset="weekly_stats", scope=str(season)),
        "season": season,
        "current_season": get_settings().nfl_season,
        "supported_seasons": list(range(get_settings().nfl_season, 2022, -1)),
        "latest_game_day": session.scalar(
            select(func.max(NflGame.gameday)).join(NflLog).where(NflLog.season == season)
        ),
    }


def summaries(
    session,
    season: int,
    kind: str,
    q: str,
    position: str,
    sort: str,
    direction: str,
    limit: int,
    offset: int,
):
    query = (
        select(NflLog, NflAthlete.name)
        .join(NflAthlete)
        .where(NflLog.season == season, NflLog.season_type == kind)
    )
    if position:
        query = query.where(NflLog.position == position)
    if q:
        query = query.where(NflAthlete.name.icontains(q, autoescape=True))
    grouped = {}
    for log, name in session.execute(query.order_by(NflLog.week)):
        item = grouped.setdefault(
            log.gsis_id,
            {
                "gsis_id": log.gsis_id,
                "name": name,
                "logs": 0,
                "stats": {m: 0 for m in METRICS},
            },
        )
        item.update(team=log.team, position=log.position)
        item["logs"] += 1
        for metric in METRICS:
            value = log.stats.get(metric)
            # Missing observations must not silently become zero or a complete total.
            item["stats"][metric] = (
                None
                if value is None or item["stats"][metric] is None
                else item["stats"][metric] + value
            )
    items = list(grouped.values())
    items.sort(key=lambda x: (x["name"].casefold(), x["gsis_id"]))
    if sort != "name":
        known = [i for i in items if i["stats"][sort] is not None]
        unknown = [i for i in items if i["stats"][sort] is None]
        known.sort(key=lambda x: x["stats"][sort], reverse=direction == "desc")
        items = known + unknown
    elif direction == "desc":
        items.reverse()
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
        "season": season,
        "season_type": kind,
    }


def game_logs(session, gsis_id: str, season: int, kind: str):
    athlete = session.get(NflAthlete, gsis_id)
    if athlete is None:
        return None
    identity = session.get(ProviderIdentity, athlete.identity_id)
    records = session.execute(
        select(NflLog, NflGame)
        .join(NflGame)
        .where(
            NflLog.gsis_id == gsis_id,
            NflLog.season == season,
            NflLog.season_type == kind,
        )
        .order_by(NflGame.gameday.desc(), NflGame.game_id.desc())
    ).all()
    return {
        "gsis_id": gsis_id,
        "name": athlete.name,
        "season": season,
        "season_type": kind,
        "identity_status": "linked" if identity.asset_id else "unresolved",
        "items": [
            {
                "game_id": log.game_id,
                "week": log.week,
                "gameday": game.gameday,
                "team": log.team,
                "opponent": log.opponent,
                "home": log.team == game.home_team,
                "stats": log.stats,
                "home_score": game.home_score,
                "away_score": game.away_score,
            }
            for log, game in records
        ],
    }


def catalog_link(session, player_id):
    if session.get(Player, player_id) is None:
        return None
    seed = session.scalar(select(ProviderIdentity).where(ProviderIdentity.player_id == player_id))
    gsis = None
    if seed and seed.asset_id:
        gsis = session.scalar(
            select(ProviderIdentity.provider_player_id).where(
                ProviderIdentity.asset_id == seed.asset_id,
                ProviderIdentity.provider == "nflverse:gsis",
                ProviderIdentity.sport == Sport.NFL,
            )
        )
    return {"gsis_id": gsis}
