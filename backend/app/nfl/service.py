import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.advanced_metrics import KEYS
from app.core.config import get_settings
from app.core.game_research import LogFilters, matches, nfl_status, schedule_context
from app.identities.models import ProviderIdentity
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import resolve_identity
from app.imports.models import ImportRun, RunStatus
from app.imports.service import fail_run, freshness, start_run, utc
from app.nfl.aggregation import Window, aggregate, historical_splits
from app.nfl.models import NflAthlete, NflGame, NflLog, NflTeamOpportunity
from app.nfl.opportunity import (
    SHARES,
    join_team_opportunities,
    normalize_team_opportunities,
    opportunity_shares,
    team_evidence,
)
from app.nfl.positions import FANTASY_POSITIONS, matches_position
from app.nfl.provider import fetch_sources, fetch_team_stats, load_espn_crosswalk, normalize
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
        team_raw = fetch_team_stats(season)
        fetched_at = datetime.now(UTC)
        games, athletes, logs, skipped = normalize(raw, schedule, season)
        team_logs = normalize_team_opportunities(team_raw, games, season)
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
                raw
                + b"\0"
                + schedule
                + b"\0"
                + team_raw
                + b"\0"
                + json.dumps(by_gsis, sort_keys=True).encode()
            ).hexdigest()
            run.rows_seen = len(logs) + skipped
            run.rows_skipped = skipped
            session.commit()
        with factory() as session:
            insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
            previous_games = set(
                session.scalars(select(NflLog.game_id).where(NflLog.season == season).distinct())
            )
            previous_teams = set(
                session.execute(
                    select(NflTeamOpportunity.team, NflTeamOpportunity.game_id).where(
                        NflTeamOpportunity.season == season
                    )
                )
            )
            if previous_games - {log["game_id"] for log in logs} or previous_teams - {
                (row["team"], row["game_id"]) for row in team_logs
            }:
                raise ValueError("Incomplete NFL replacement snapshot")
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
            session.execute(delete(NflTeamOpportunity).where(NflTeamOpportunity.season == season))
            for start in range(0, len(logs), 200):
                session.execute(insert(NflLog).values(logs[start : start + 200]))
            for start in range(0, len(team_logs), 200):
                session.execute(
                    insert(NflTeamOpportunity).values(
                        [{**row, "import_run_id": run_id} for row in team_logs[start : start + 200]]
                    )
                )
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
            "team_game_logs": len(team_logs),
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
    coverage = session.execute(
        select(
            func.count(),
            func.count(NflTeamOpportunity.attempts),
            func.count(NflTeamOpportunity.carries),
            func.count(NflTeamOpportunity.targets),
            NflTeamOpportunity.import_run_id,
        )
        .select_from(NflTeamOpportunity)
        .where(NflTeamOpportunity.season == season)
        .group_by(NflTeamOpportunity.import_run_id)
    ).one_or_none()
    team_rows, attempts, carries, targets, team_run_id = coverage or (0, 0, 0, 0, None)
    return {
        **freshness(session, source="nflverse", dataset="weekly_stats", scope=str(season)),
        "season": season,
        "current_season": get_settings().nfl_season,
        "supported_seasons": list(range(get_settings().nfl_season, 2022, -1)),
        "latest_game_day": session.scalar(
            select(func.max(NflGame.gameday)).join(NflLog).where(NflLog.season == season)
        ),
        "team_opportunity_coverage": {
            "team_game_logs": team_rows,
            "known_counts": {"attempts": attempts, "carries": carries, "targets": targets},
            "import_run_id": team_run_id,
        },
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
    window: Window = Window(),
    basis: str = "totals",
):
    query = (
        select(NflLog, NflGame, NflAthlete.name, NflTeamOpportunity)
        .select_from(NflLog)
        .join(NflGame, NflLog.game_id == NflGame.game_id)
        .join(NflAthlete)
        .where(NflLog.season == season, NflLog.season_type == kind)
    )
    if q:
        query = query.where(NflAthlete.name.icontains(q, autoescape=True))
    grouped = {}
    teams = {}
    for log, game, name, team in session.execute(join_team_opportunities(query)):
        teams[(log.game_id, log.team)] = team
        grouped.setdefault(log.gsis_id, {"name": name, "records": []})["records"].append(
            (log, game)
        )
    items = []
    for gsis, group in grouped.items():
        records = window.select(group["records"])
        if not records:
            continue
        latest = records[0][0]
        # Position filtering selects players by their latest selected observation;
        # it does not remove older logs and silently change their denominator.
        if latest.position not in FANTASY_POSITIONS or not matches_position(
            latest.position, position
        ):
            continue
        items.append(
            {
                "gsis_id": gsis,
                "name": group["name"],
                "team": latest.team,
                "position": latest.position,
                **aggregate(records, window),
                "opportunity_shares": opportunity_shares(records, teams),
            }
        )
    items.sort(key=lambda x: (x["name"].casefold(), x["gsis_id"]))
    if sort in SHARES or sort in KEYS["NFL"]:
        group = "opportunity_shares" if sort in SHARES else "advanced_metrics"
        known = [item for item in items if item[group][sort]["value"] is not None]
        unknown = [item for item in items if item[group][sort]["value"] is None]
        known.sort(key=lambda item: item[group][sort]["value"], reverse=direction == "desc")
        items = known + unknown
    elif sort != "name":
        field = "averages" if basis == "averages" else "stats"
        known = [i for i in items if i[field][sort] is not None]
        unknown = [i for i in items if i[field][sort] is None]
        known.sort(key=lambda x: x[field][sort], reverse=direction == "desc")
        items = known + unknown
    elif direction == "desc":
        items.reverse()
    source_status = freshness(session, source="nflverse", dataset="weekly_stats", scope=str(season))
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
        "season": season,
        "season_type": kind,
        "selection": window.describe(),
        "basis": basis,
        "source": "nflverse",
        "last_successful_run": source_status["last_successful_run"],
        "source_status": source_status,
    }


def game_logs(
    session, gsis_id: str, season: int, kind: str, window: Window = Window(), filters=LogFilters()
):
    athlete = session.get(NflAthlete, gsis_id)
    if athlete is None:
        return None
    identity = session.get(ProviderIdentity, athlete.identity_id)
    rows = session.execute(
        join_team_opportunities(
            select(NflLog, NflGame, NflTeamOpportunity)
            .select_from(NflLog)
            .join(NflGame, NflLog.game_id == NflGame.game_id)
            .where(
                NflLog.gsis_id == gsis_id,
                NflLog.season == season,
                NflLog.season_type == kind,
            )
            .order_by(NflGame.gameday.desc(), NflGame.game_id.desc())
        )
    ).all()
    teams = {(log.game_id, log.team): team for log, game, team in rows}
    records = [(log, game) for log, game, team in rows]
    latest_position = (
        records[0][0].position
        if records
        else session.scalar(
            select(NflLog.position)
            .join(NflGame)
            .where(NflLog.gsis_id == gsis_id)
            .order_by(NflGame.gameday.desc(), NflLog.game_id.desc())
            .limit(1)
        )
    )
    if latest_position is not None and latest_position not in FANTASY_POSITIONS:
        return None
    records = window.select(
        [
            (log, game)
            for log, game in records
            if matches(log, nfl_status(game), "recorded", filters)
        ]
    )
    return {
        "gsis_id": gsis_id,
        "name": athlete.name,
        "position": latest_position,
        "season": season,
        "season_type": kind,
        "identity_status": "linked" if identity.asset_id else "unresolved",
        "summary": {
            **aggregate(records, window),
            "opportunity_shares": opportunity_shares(records, teams),
        },
        "splits": historical_splits(records, sport="NFL", teams=teams),
        "selection": window.describe(),
        "source": "nflverse",
        "source_status": freshness(
            session, source="nflverse", dataset="weekly_stats", scope=str(season)
        ),
        "total": len(records),
        "limit": filters.limit,
        "offset": filters.offset,
        "summary_scope": "all matching selected records before pagination",
        "schedule": schedule_context(
            session, "NFL", gsis_id, season, kind, datetime.now(UTC).date()
        ),
        "corrections": (
            "Current corrected snapshot; last successful run identifies the version. "
            "No per-stat revision history."
        ),
        "last_successful_run": freshness(
            session, source="nflverse", dataset="weekly_stats", scope=str(season)
        )["last_successful_run"],
        "items": [
            {
                "game_id": log.game_id,
                "week": log.week,
                "gameday": game.gameday,
                "team": log.team,
                "opponent": log.opponent,
                "home": log.team == game.home_team,
                "stats": log.stats,
                "team_opportunity": team_evidence(teams.get((log.game_id, log.team))),
                "home_score": game.home_score,
                "away_score": game.away_score,
                "game_status": nfl_status(game),
                "participation": "recorded",
            }
            for log, game in records[filters.offset : filters.offset + filters.limit]
        ],
    }


def catalog_link(session, player_id):
    player = session.get(Player, player_id)
    if player is None or (player.sport == Sport.NFL and player.position not in FANTASY_POSITIONS):
        return None
    seed = session.scalar(select(ProviderIdentity).where(ProviderIdentity.player_id == player_id))
    gsis = None
    if seed and seed.asset_id:
        matches = session.scalars(
            select(ProviderIdentity.provider_player_id).where(
                ProviderIdentity.asset_id == seed.asset_id,
                ProviderIdentity.provider == "nflverse:gsis",
                ProviderIdentity.sport == Sport.NFL,
            )
        ).all()
        if len(matches) == 1:
            gsis = matches[0]
    return {"gsis_id": gsis}
