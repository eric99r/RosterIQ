"""Canonical discovery over provider identities; names are search terms, never join keys."""

import unicodedata
from math import fsum
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select

from app.core.config import get_settings
from app.identities.models import AssetType, FantasyAsset, ProviderIdentity
from app.imports.models import ImportRun
from app.imports.service import freshness
from app.nba.models import NbaAthlete, NbaLog, NbaPosition
from app.nba.positions import matches_position as nba_matches
from app.nba.provider import METRICS as NBA_METRICS
from app.nba.provider import RATES as NBA_RATES
from app.nba.scoring import fantasy_points
from app.nfl.aggregation import Window, aggregate
from app.nfl.defense_provider import METRICS as DEFENSE_METRICS
from app.nfl.models import DefenseLog, DefenseUnit, NflAthlete, NflGame, NflLog
from app.nfl.positions import FANTASY_POSITIONS, matches_position
from app.players.models import Player, Sport


def normalized(value):
    """Case/accent insensitive, punctuation and whitespace independent; no invented nicknames."""
    return "".join(
        char for char in unicodedata.normalize("NFKD", value).casefold() if char.isalnum()
    )


def search_match(entry, query, needle, team):
    def team_key(value):
        code = (value or "").upper()
        return "LAR" if entry["sport"] == Sport.NFL and code == "LA" else code

    if team and team_key(entry["team"]) != team_key(team):
        return False
    # Treat punctuation-only search as literal.
    return not query or any(
        needle in normalized(name) if needle else query.casefold() in name.casefold()
        for name in [entry["name"], *entry["aliases"]]
    )


def latest_observations(session, sport):
    log, athlete, key = (
        (NbaLog, NbaAthlete, NbaLog.espn_id)
        if sport == Sport.NBA
        else (NflLog, NflAthlete, NflLog.gsis_id)
    )
    day = NbaLog.gameday if sport == Sport.NBA else NflGame.gameday
    query = (
        select(
            athlete.identity_id.label("identity_id"),
            key.label("source_id"),
            log.team,
            (
                func.coalesce(NbaPosition.positions, log.position)
                if sport == Sport.NBA
                else log.position
            ).label("position"),
            log.season,
            day.label("gameday"),
            func.row_number()
            .over(partition_by=key, order_by=(day.desc(), log.game_id.desc()))
            .label("rank"),
        )
        .select_from(log)
        .join(athlete)
    )
    if sport == Sport.NFL:
        query = query.join(NflGame)
    else:
        query = query.outerjoin(
            NbaPosition, (NbaPosition.espn_id == key) & (NbaPosition.season == log.season)
        )
    ranked = query.subquery()
    return {
        row.identity_id: dict(row._mapping)
        for row in session.execute(select(ranked).where(ranked.c.rank == 1))
    }


def populate_nba_catalog(session):
    """Idempotently expose verified ESPN IDs in the legacy catalog without resolving names.

    Derive attributes from the latest persisted observation across all imported seasons,
    so refreshing an older season cannot regress team/position. Caller owns transaction.
    """
    observations = latest_observations(session, Sport.NBA)
    identities = session.scalars(
        select(ProviderIdentity).where(
            ProviderIdentity.id.in_(observations),
            ProviderIdentity.sport == Sport.NBA,
        )
    ).all()
    existing = {
        (row.provider, row.provider_player_id): row
        for row in session.scalars(select(Player).where(Player.sport == Sport.NBA))
    }
    for identity in identities:
        observation = observations[identity.id]
        player = existing.get((identity.provider, identity.provider_player_id))
        if player is None:
            player = Player(
                id=uuid5(
                    NAMESPACE_URL, f"rosteriq:NBA:{identity.provider}:{identity.provider_player_id}"
                ),
                provider=identity.provider,
                provider_player_id=identity.provider_player_id,
                sport=Sport.NBA,
                name=identity.source_name,
            )
            session.add(player)
            session.flush()
        player.team = observation["team"] or None
        player.position = observation["position"] or None
        if identity.player_id not in (None, player.id):
            raise ValueError("NBA identity already belongs to another catalog record")
        identity.player_id = player.id
    session.flush()
    return len(identities)


def discover(
    session,
    sport=None,
    q="",
    team="",
    position="",
    resolution="all",
    sort="name",
    direction="asc",
    limit=20,
    offset=0,
    asset_type="ATHLETE",
    roster_status="",
    current_only=False,
    include_stats=False,
    stat_basis="averages",
    ranked_only=False,
):
    filters = [ProviderIdentity.asset_type == AssetType(asset_type)]
    if sport:
        filters.append(ProviderIdentity.sport == sport)
    observations = {}
    if asset_type != "TEAM_DEFENSE":
        for selected in [sport] if sport else [Sport.NBA, Sport.NFL]:
            observations.update(latest_observations(session, selected))
    groups = {}
    defenses = (
        {str(unit.asset_id): unit for unit in session.scalars(select(DefenseUnit))}
        if asset_type == "TEAM_DEFENSE"
        else {}
    )
    query = (
        select(ProviderIdentity, FantasyAsset, Player)
        .outerjoin(FantasyAsset, ProviderIdentity.asset_id == FantasyAsset.id)
        .outerjoin(Player, ProviderIdentity.player_id == Player.id)
        .where(*filters)
    )
    for identity, asset, player in session.execute(query):
        key = f"athlete:{asset.id}" if asset else f"identity:{identity.id}"
        entry = groups.setdefault(
            key,
            {
                "id": key,
                "canonical_id": str(asset.id) if asset else None,
                "name": asset.name if asset else identity.source_name,
                "sport": identity.sport,
                "asset_type": identity.asset_type,
                "resolution": "resolved" if asset else "unresolved",
                "aliases": set(),
                "sources": [],
                "observations": [],
                "catalog": [],
            },
        )
        entry["aliases"].update([identity.source_name, player.name if player else entry["name"]])
        observation = observations.get(identity.id)
        defense = defenses.get(str(identity.asset_id))
        entry["sources"].append(
            {
                "provider": identity.provider,
                "provider_player_id": identity.provider_player_id,
                "identity_id": str(identity.id),
                "catalog_id": str(player.id) if player else None,
                "provenance": identity.provenance,
                "review_reason": identity.review_reason,
                "research": (
                    {"player": observation["source_id"], "season": observation["season"]}
                    if observation
                    else {"player": defense.team, "season": None, "asset_type": "TEAM_DEFENSE"}
                    if defense
                    else None
                ),
            }
        )
        if observation:
            entry["observations"].append(observation)
        if player:
            entry["catalog"].append(player)
    items = []
    needle = normalized(q)
    for entry in groups.values():
        observed = sorted(
            entry.pop("observations"),
            key=lambda row: (row["gameday"], row["source_id"]),
            reverse=True,
        )
        catalog = sorted(entry.pop("catalog"), key=lambda row: (row.provider, str(row.id)))
        latest = observed[0] if observed else None
        entry.update(
            {
                "team": latest["team"] or None
                if latest
                else (catalog[0].team if catalog else None),
                "position": latest["position"] or None
                if latest
                else (catalog[0].position if catalog else None),
                "last_observed": latest["gameday"] if latest else None,
                "attributes_basis": "last recorded game; not a current roster"
                if latest
                else "catalog; observation date unknown",
            }
        )
        evidence = [
            {
                "provider": p.provider,
                "team": p.roster_team,
                "status": p.roster_status,
                "freshness": p.roster_freshness,
                "raw_status": p.provider_status,
                "active": p.provider_active,
                "fetched_at": p.roster_fetched_at,
                "observed_at": p.roster_observed_at,
                "nflverse": p.nflverse_roster,
            }
            for p in catalog
            if p.roster_present is not None or p.nflverse_roster
        ]
        evidence.sort(key=lambda e: (e["freshness"] != "fresh", e["provider"]))
        statuses = {(e["team"], e["status"]) for e in evidence if e["freshness"] == "fresh"}
        entry["roster_status"] = (
            "conflicting"
            if len(statuses) > 1
            else (evidence[0]["status"] if evidence else "unknown")
        )
        entry["roster_freshness"] = evidence[0]["freshness"] if evidence else "unknown"
        entry["roster_evidence"] = evidence
        entry["last_observed_team"] = latest["team"] if latest else None
        if evidence:
            entry["team"] = evidence[0]["team"] if len(statuses) <= 1 else None
            entry["attributes_basis"] = "provider roster snapshot; see freshness"
        if (
            roster_status
            and roster_status
            != entry["roster_freshness" if roster_status == "stale" else "roster_status"]
        ):
            continue
        entry["aliases"] = sorted(entry["aliases"])
        if entry["asset_type"] == AssetType.TEAM_DEFENSE:
            defense = defenses.get(entry["canonical_id"])
            entry.update(
                team=defense.team if defense else None,
                position="D/ST",
                attributes_basis="verified team defense franchise identity",
            )
        elif current_only:
            current = (
                get_settings().nba_season
                if entry["sport"] == Sport.NBA
                else get_settings().nfl_season
            )
            season_record = latest is not None and latest["season"] == current
            roster_record = entry["roster_status"] == "team_reported" and any(
                e["active"] is True and e["freshness"] == "fresh" for e in evidence
            )
            if entry["roster_status"] in ("retired", "free_agent") or not (
                season_record or roster_record
            ):
                continue
        entry["sources"].sort(key=lambda row: (row["provider"], row["provider_player_id"]))
        if not ranked_only and not search_match(entry, q, needle, team):
            continue
        if (
            entry["sport"] == Sport.NFL
            and entry["asset_type"] == AssetType.ATHLETE
            and entry["position"] not in FANTASY_POSITIONS
        ):
            continue
        if position == "FANTASY" and (
            entry["sport"] != Sport.NFL or entry["asset_type"] != AssetType.ATHLETE
        ):
            continue
        match_position = nba_matches if entry["sport"] == Sport.NBA else matches_position
        if (
            position
            and position != "FANTASY"
            and not match_position(entry["position"], position.upper())
        ):
            continue
        if resolution != "all" and entry["resolution"] != resolution:
            continue
        items.append(entry)
    items.sort(key=lambda row: (normalized(row["name"]), row["id"]))
    if sort == "performance" or ranked_only:
        scores = season_scores(session, items, stat_basis)
        known = [row for row in items if row["id"] in scores]
        known.sort(key=lambda row: scores[row["id"]], reverse=direction == "desc")
        for rank, entry in enumerate(known, 1):
            entry["rank"] = rank
        if ranked_only:
            # Preserve the sport/position rank when looking up a team or name.
            items = [row for row in known if search_match(row, q, needle, team)]
        else:
            items = known + [row for row in items if row["id"] not in scores]
    elif sort == "last_observed":
        known = [row for row in items if row["last_observed"] is not None]
        unknown = [row for row in items if row["last_observed"] is None]
        known.sort(key=lambda row: row["last_observed"], reverse=direction == "desc")
        items = known + unknown
    elif direction == "desc":
        items.reverse()
    runs = session.execute(
        select(ImportRun.source, ImportRun.dataset, ImportRun.scope).distinct()
    ).all()
    source_status = [
        freshness(session, source=source, dataset=dataset, scope=scope)
        for source, dataset, scope in sorted(runs)
        if (
            not sport
            or (sport == Sport.NBA and source == "sportsdataverse")
            or (sport == Sport.NFL and source in ("sleeper", "nflverse"))
        )
    ]
    page = items[offset : offset + limit]
    if include_stats or sort == "performance" or ranked_only:
        attach_season_stats(session, page)
    return {
        "items": page,
        "total": len(items),
        "limit": limit,
        "offset": offset,
        "source_status": source_status,
        "coverage": (
            "Imported identities only; unresolved records remain separate. "
            "Team/position reflect last recorded evidence, not current eligibility."
        ),
    }


def season_sources(entries):
    """Group exact source IDs by sport so ranking and display use identical evidence."""
    for sport, model, key, metrics, rates in (
        (Sport.NBA, NbaLog, NbaLog.espn_id, NBA_METRICS, NBA_RATES),
        (Sport.NFL, NflLog, NflLog.gsis_id, None, None),
        (Sport.NFL, DefenseLog, DefenseLog.team, DEFENSE_METRICS, {}),
    ):
        season = get_settings().nba_season if sport == Sport.NBA else get_settings().nfl_season
        targets = {}
        for entry in entries:
            if entry["sport"] != sport or (entry["asset_type"] == AssetType.TEAM_DEFENSE) != (
                model is DefenseLog
            ):
                continue
            keys = {
                source["research"]["player"] for source in entry["sources"] if source["research"]
            }
            if len(keys) == 1:
                targets.setdefault(next(iter(keys)), []).append(entry)
        if not targets:
            continue
        criteria = [key.in_(targets), model.season == season, model.season_type == "REG"]
        if sport == Sport.NBA:
            criteria.append(NbaLog.did_not_play.is_(False))
        yield sport, model, key, metrics, rates, season, targets, criteria


def season_scores(session, entries, basis):
    """Read score inputs only. Compute full stat lines and advanced metrics for one page."""
    scores = {}
    for sport, model, key, _, _, _, targets, criteria in season_sources(entries):
        values = {}
        for source_id, stats in session.execute(select(key, model.stats).where(*criteria)):
            if sport == Sport.NBA:
                value = fantasy_points(stats)
            else:
                value = stats.get("sacks" if model is DefenseLog else "fantasy_points_ppr")
            values.setdefault(source_id, []).append(value)
        for source_id, points in values.items():
            if None in points:
                continue
            score = fsum(points)
            if basis == "averages":
                score /= len(points)
            for entry in targets[source_id]:
                scores[entry["id"]] = score
    return scores


def attach_season_stats(session, entries):
    for entry in entries:
        entry["season_stats"] = None
    for sport, model, key, metrics, rates, season, targets, criteria in season_sources(entries):
        query = select(model, NflGame if sport == Sport.NFL else model).where(*criteria)
        if sport == Sport.NFL:
            query = query.join(NflGame, model.game_id == NflGame.game_id)
        grouped = {}
        for log, game in session.execute(query):
            grouped.setdefault(getattr(log, key.key), []).append((log, game))
        for source_id, records in grouped.items():
            summary = (
                aggregate(
                    records,
                    Window(),
                    metrics,
                    rates,
                    sport="D/ST" if model is DefenseLog else sport,
                )
                if metrics
                else aggregate(records, Window())
            )
            for entry in targets[source_id]:
                entry["season_stats"] = {"season": season, **summary}
