from collections import defaultdict

from sqlalchemy import select

from app.identities.models import FantasyAsset, ProviderIdentity
from app.identities.statistics import unique_statistical_id
from app.nba.models import NbaAthlete
from app.nfl.models import DefenseUnit, NflAthlete
from app.players.models import Sport
from app.profiles import espn_sync, roster_service, service, yahoo_sync
from app.profiles.models import Platform
from app.profiles.research.schemas import LeagueEvidence, ResearchContext
from app.profiles.roster_models import RosterEntry, SnapshotTeam
from app.providers.espn_league import EspnError
from app.providers.yahoo import YahooError


def statistical_keys(session, sport, asset_ids):
    athlete, key = (
        (NbaAthlete, NbaAthlete.espn_id) if sport == Sport.NBA else (NflAthlete, NflAthlete.gsis_id)
    )
    candidates = defaultdict(list)
    query = (
        select(ProviderIdentity.asset_id, key)
        .join(athlete, athlete.identity_id == ProviderIdentity.id)
        .where(
            ProviderIdentity.asset_id.in_(asset_ids),
            ProviderIdentity.provenance != "players API",
        )
    )
    for asset_id, value in session.execute(query):
        candidates[asset_id].append(value)
    if sport == Sport.NFL:
        for asset_id, team in session.execute(
            select(DefenseUnit.asset_id, DefenseUnit.team).where(
                DefenseUnit.asset_id.in_(asset_ids)
            )
        ):
            candidates[asset_id].append(team)
    return {asset_id: unique_statistical_id(keys) for asset_id, keys in candidates.items()}


def load_provider(session, platform, managed_id, offset):
    load = (
        espn_sync.read_availability if platform == Platform.ESPN else yahoo_sync.read_availability
    )
    # Each provider page is positive evidence only. A missing row has no availability status.
    return [
        (status, load(session, managed_id, code, offset))
        for code, status in (("FA", "available"), ("W", "waivers"))
    ]


def read_context(session, managed_id, offset, snapshot_id):
    managed = service.get_managed_team(session, managed_id)
    league = managed.league
    roster = roster_service.read_roster(session, managed_id)
    snapshot = roster.snapshot
    settings = roster.settings_version
    if snapshot_id is not None and (snapshot is None or snapshot.id != snapshot_id):
        raise service.ProfileConflict("The current roster changed. Reload league context.")

    provider_status = "unchecked"
    provider_time = next_offset = None
    pages = []
    if league.platform == Platform.SLEEPER:
        provider_status = "unsupported"
    elif roster.freshness != "fresh" or roster.ownership_coverage != "complete_league":
        provider_status = "needs_snapshot"
    elif offset is not None:
        try:
            pages = load_provider(session, league.platform, managed_id, offset)
            provider_status = "checked"
            provider_time = min(page["observed_at"] for _, page in pages)
            if offset < 10000 and any(page["next_offset"] is not None for _, page in pages):
                next_offset = offset + 25
        except (EspnError, YahooError, service.InvalidProfile, service.ProfileNotFound):
            provider_status = "unavailable"

    owned = (
        session.execute(
            select(RosterEntry, SnapshotTeam.team_id)
            .join(SnapshotTeam, RosterEntry.snapshot_team_id == SnapshotTeam.id)
            .where(SnapshotTeam.snapshot_id == snapshot.id)
        ).all()
        if snapshot
        else []
    )
    native_ids = {entry.provider_player_id for entry, _ in owned}
    native_ids.update(item["provider_player_id"] for _, page in pages for item in page["items"])
    namespace = f"{league.platform.value}:{league.sport.value.lower()}"
    native = {
        identity.provider_player_id: (identity, name)
        for identity, name in session.execute(
            select(ProviderIdentity, FantasyAsset.name)
            .join(FantasyAsset, FantasyAsset.id == ProviderIdentity.asset_id)
            .where(
                ProviderIdentity.provider == namespace,
                ProviderIdentity.sport == league.sport,
                ProviderIdentity.provider_player_id.in_(native_ids),
                ProviderIdentity.asset_id.is_not(None),
                ProviderIdentity.provenance != "players API",
            )
        )
    }
    keys = statistical_keys(
        session, league.sport, {identity.asset_id for identity, _ in native.values()}
    )
    entries = {}
    for entry, team_id in owned:
        identity, name = native.get(entry.provider_player_id, (None, None))
        if not identity or identity.asset_type != entry.asset_type:
            continue
        on_my_team = team_id == managed.team.id
        if identity.asset_id not in entries or on_my_team:
            entries[identity.asset_id] = LeagueEvidence(
                asset_id=identity.asset_id,
                name=name,
                asset_type=identity.asset_type,
                statistical_key=keys.get(identity.asset_id),
                status="owned",
                on_my_team=on_my_team,
                eligible_positions=entry.eligible_positions,
            )
    owned_ids = set(entries)
    contradictory = set()
    for status, page in pages:
        for item in page["items"]:
            identity, name = native.get(item["provider_player_id"], (None, None))
            if not identity or identity.asset_id in owned_ids or identity.asset_id in contradictory:
                continue
            existing = entries.get(identity.asset_id)
            if existing and existing.status != status:
                contradictory.add(identity.asset_id)
                del entries[identity.asset_id]
                continue
            entries[identity.asset_id] = LeagueEvidence(
                asset_id=identity.asset_id,
                name=name,
                asset_type=identity.asset_type,
                statistical_key=keys.get(identity.asset_id),
                status=status,
                eligible_positions=item["eligible_positions"],
            )
    return ResearchContext(
        platform=league.platform,
        sport=league.sport,
        season=league.season,
        snapshot_id=snapshot.id if snapshot else None,
        observed_at=snapshot.source_as_of if snapshot else None,
        freshness=roster.freshness,
        coverage=roster.ownership_coverage,
        settings_version=settings.version if settings else None,
        scoring_format=settings.settings.scoring_format if settings else None,
        missing_settings=settings.missing_settings if settings else [],
        provider_status=provider_status,
        provider_observed_at=provider_time,
        next_offset=next_offset,
        entries=list(entries.values()),
    )
