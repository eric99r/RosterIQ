"""Private roster import and snapshot reads. Source IDs remain the matching key."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.identities.models import ProviderIdentity
from app.imports.service import utc
from app.profiles.models import (
    FantasyTeam,
    LeagueSeason,
    LeagueSettingsVersion,
    ManagedTeam,
    PlatformAccount,
)
from app.profiles.roster_models import (
    RosterEntry,
    RosterImportAttempt,
    RosterSnapshot,
    SnapshotTeam,
)
from app.profiles.roster_schemas import (
    AttemptRead,
    EntryRead,
    ImportPreview,
    ImportResult,
    PreviewEntry,
    RosterImport,
    RosterRead,
    SnapshotRead,
)
from app.profiles.service import InvalidProfile, ProfileConflict, ProfileNotFound, settings_view


def namespace(data: RosterImport):
    return f"{data.league.platform.value}:{data.league.sport.value.lower()}"


def fingerprint(data: RosterImport, source="manual"):
    document = data.model_dump(mode="json")
    if document["roster_date"] is None:
        del document["roster_date"]
    if document["roster_period"] is None:
        del document["roster_period"]
    if source != "manual":
        document["source"] = source
    document["teams"].sort(key=lambda team: team["external_team_id"])
    for team in document["teams"]:
        if team["waiver_state"] is None:
            del team["waiver_state"]
        elif team["waiver_state"]["acquisitions"] is None:
            del team["waiver_state"]["acquisitions"]
        team["entries"].sort(key=lambda entry: entry["provider_player_id"])
    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def matching_identities(session, data, lock=False):
    query = select(ProviderIdentity).where(
        ProviderIdentity.provider == namespace(data),
        ProviderIdentity.sport == data.league.sport,
        ProviderIdentity.provider_player_id.in_(
            [entry.provider_player_id for team in data.teams for entry in team.entries]
        ),
    )
    if lock:
        query = query.order_by(ProviderIdentity.id).with_for_update()
    return {identity.provider_player_id: identity for identity in session.scalars(query)}


def preview_rows(data, identities):
    rows = []
    assets = set()
    for team_index, team in enumerate(data.teams):
        for entry_index, entry in enumerate(team.entries):
            identity = identities.get(entry.provider_player_id)
            row = f"teams[{team_index}].entries[{entry_index}]"
            if identity and identity.asset_type != entry.asset_type:
                raise InvalidProfile(f"{row}: provider ID already has another asset type")
            if identity and identity.provenance == "players API":
                raise InvalidProfile(f"{row}: provider identity requires review")
            asset = identity.asset_id if identity else None
            if asset is not None and asset in assets:
                raise InvalidProfile(f"{row}: duplicate canonical asset")
            if asset is not None:
                assets.add(asset)
            rows.append(
                PreviewEntry(
                    external_team_id=team.external_team_id,
                    row=entry_index,
                    provider_player_id=entry.provider_player_id,
                    name=entry.name,
                    slot=entry.slot,
                    slot_kind=entry.slot_kind,
                    slot_index=entry.slot_index,
                    asset_type=entry.asset_type,
                    resolution="resolved" if asset else "unresolved",
                    identity_id=identity.id if identity else None,
                    asset_id=asset,
                )
            )
    return rows


def find_replay(session, managed, hash_value):
    if managed is None:
        return None
    return session.scalar(
        select(RosterSnapshot).where(
            RosterSnapshot.managed_team_id == managed.id,
            RosterSnapshot.fingerprint == hash_value,
        )
    )


def validate_order(session, data, managed):
    if managed is None:
        return
    latest = current_snapshot(session, managed.id)
    if latest and utc(latest.source_as_of) > data.source_as_of:
        raise ProfileConflict("Roster snapshot is older than the current snapshot")
    if session.scalar(
        select(RosterSnapshot.id).where(
            RosterSnapshot.managed_team_id == managed.id,
            RosterSnapshot.source_as_of == data.source_as_of,
            RosterSnapshot.scope == data.scope,
        )
    ):
        raise ProfileConflict("Different snapshot already exists at this timestamp and scope")


def replay_rows(session, data, snapshot):
    query = (
        select(RosterEntry, FantasyTeam.external_team_id)
        .join(SnapshotTeam, RosterEntry.snapshot_team_id == SnapshotTeam.id)
        .join(FantasyTeam, SnapshotTeam.team_id == FantasyTeam.id)
        .where(SnapshotTeam.snapshot_id == snapshot.id)
    )
    entries = {
        (team_id, entry.provider_player_id): entry for entry, team_id in session.execute(query)
    }
    rows = []
    for team in data.teams:
        for index, item in enumerate(team.entries):
            entry = entries[(team.external_team_id, item.provider_player_id)]
            rows.append(
                PreviewEntry(
                    external_team_id=team.external_team_id,
                    row=index,
                    provider_player_id=entry.provider_player_id,
                    name=entry.imported_name,
                    slot=entry.slot,
                    slot_kind=entry.slot_kind,
                    slot_index=entry.slot_index,
                    asset_type=entry.asset_type,
                    resolution="resolved" if entry.asset_id_at_import else "unresolved",
                    identity_id=entry.identity_id,
                    asset_id=entry.asset_id_at_import,
                )
            )
    return rows


def preview(session, data, source="manual"):
    hash_value = fingerprint(data, source)
    managed = managed_lookup(session, data)
    replay = find_replay(session, managed, hash_value)
    if replay:
        rows = replay_rows(session, data, replay)
    else:
        validate_order(session, data, managed)
        league = league_lookup(session, data)
        if league is not None:
            validate_settings_order(session, league, data)
        rows = preview_rows(data, matching_identities(session, data))
    return ImportPreview(
        scope=data.scope,
        source_as_of=data.source_as_of,
        roster_date=data.roster_date,
        roster_period=data.roster_period,
        teams=len(data.teams),
        entries=len(rows),
        unresolved=sum(row.resolution == "unresolved" for row in rows),
        missing_settings=data.league.settings.missing_settings(),
        rows=rows,
        fingerprint=hash_value,
        replayed=replay is not None,
    )


def account_lookup(session, data):
    return session.scalar(
        select(PlatformAccount).where(
            PlatformAccount.platform == data.account.platform,
            PlatformAccount.external_account_id == data.account.external_account_id,
        )
    )


def league_lookup(session, data, lock=False):
    query = select(LeagueSeason).where(
        LeagueSeason.platform == data.league.platform,
        LeagueSeason.sport == data.league.sport,
        LeagueSeason.external_league_id == data.league.external_league_id,
        LeagueSeason.season == data.league.season,
    )
    return session.scalar(query.with_for_update() if lock else query)


def managed_lookup(session, data):
    return session.scalar(
        select(ManagedTeam)
        .join(PlatformAccount, ManagedTeam.account_id == PlatformAccount.id)
        .join(FantasyTeam, ManagedTeam.team_id == FantasyTeam.id)
        .join(LeagueSeason, FantasyTeam.league_season_id == LeagueSeason.id)
        .where(
            PlatformAccount.platform == data.account.platform,
            PlatformAccount.external_account_id == data.account.external_account_id,
            LeagueSeason.platform == data.league.platform,
            LeagueSeason.sport == data.league.sport,
            LeagueSeason.season == data.league.season,
            LeagueSeason.external_league_id == data.league.external_league_id,
            FantasyTeam.external_team_id == data.managed_external_team_id,
        )
    )


def current_snapshot(session, managed_id):
    return session.scalar(
        select(RosterSnapshot)
        .where(RosterSnapshot.managed_team_id == managed_id)
        .order_by(
            RosterSnapshot.source_as_of.desc(),
            case((RosterSnapshot.scope == "league", 0), else_=1),
            RosterSnapshot.id,
        )
        .limit(1)
    )


def attempt(
    session, managed_id, started, snapshot=None, replayed=False, source="manual", error_summary=None
):
    session.add(
        RosterImportAttempt(
            managed_team_id=managed_id,
            snapshot_id=snapshot.id if snapshot else None,
            source=snapshot.source if snapshot else source,
            started_at=started,
            ended_at=datetime.now(UTC),
            status="succeeded" if snapshot else "failed",
            replayed=replayed,
            error_summary=None
            if snapshot
            else (error_summary or "Roster import failed; previous snapshot retained"),
        )
    )


def current_settings(session, league_id):
    return session.scalar(
        select(LeagueSettingsVersion)
        .where(LeagueSettingsVersion.league_season_id == league_id)
        .order_by(LeagueSettingsVersion.version.desc())
        .limit(1)
    )


def validate_settings_order(session, league, data):
    current = current_settings(session, league.id)
    document = data.league.settings.model_dump(mode="json")
    if current is not None and current.settings == document:
        return current
    # An older roster from a different managed team must not replace newer league rules.
    latest_source = session.scalar(
        select(func.max(RosterSnapshot.source_as_of))
        .join(ManagedTeam, RosterSnapshot.managed_team_id == ManagedTeam.id)
        .join(FantasyTeam, ManagedTeam.team_id == FantasyTeam.id)
        .where(FantasyTeam.league_season_id == league.id)
    )
    if latest_source and utc(latest_source) >= data.source_as_of:
        raise ProfileConflict(
            "Older or simultaneous roster data conflicts with current league settings"
        )
    return current


def stage_settings(session, league, data):
    current = validate_settings_order(session, league, data)
    document = data.league.settings.model_dump(mode="json")
    if current is not None and current.settings == document:
        return current
    row = LeagueSettingsVersion(
        league_season_id=league.id, version=current.version + 1 if current else 1, settings=document
    )
    session.add(row)
    session.flush()
    return row


def snapshot_counts(session, snapshot_id):
    query = (
        select(func.count(RosterEntry.id), func.count(RosterEntry.asset_id_at_import))
        .join(SnapshotTeam, RosterEntry.snapshot_team_id == SnapshotTeam.id)
        .where(SnapshotTeam.snapshot_id == snapshot_id)
    )
    total, resolved = session.execute(query).one()
    return total, total - resolved


def remember_replay(session, managed, snapshot, started):
    total, unresolved = snapshot_counts(session, snapshot.id)
    attempt(session, managed.id, started, snapshot, replayed=True)
    return ImportResult(
        managed_team_id=managed.id,
        snapshot_id=snapshot.id,
        replayed=True,
        entries=total,
        unresolved=unresolved,
    )


def stage_import(session, data, started, source="manual"):
    hash_value = fingerprint(data, source)
    existing = managed_lookup(session, data)
    replay = find_replay(session, existing, hash_value)
    if replay:
        return remember_replay(session, existing, replay, started)
    validate_order(session, data, existing)
    preview_rows(data, matching_identities(session, data))
    account = account_lookup(session, data)
    if account is None:
        account = PlatformAccount(**data.account.model_dump())
        session.add(account)
        session.flush()
    league = league_lookup(session, data, lock=True)
    if league is None:
        league = LeagueSeason(**data.league.model_dump(exclude={"settings"}))
        session.add(league)
        session.flush()
    managed = managed_lookup(session, data)
    if managed:
        replay = find_replay(session, managed, hash_value)
        if replay:
            return remember_replay(session, managed, replay, started)
        validate_order(session, data, managed)
    version = stage_settings(session, league, data)
    if data.account.display_name is not None:
        account.display_name = data.account.display_name
    if data.league.name is not None:
        league.name = data.league.name
    teams = {
        team.external_team_id: team
        for team in session.scalars(
            select(FantasyTeam).where(FantasyTeam.league_season_id == league.id)
        )
    }
    for imported in data.teams:
        team = teams.get(imported.external_team_id)
        if team is None:
            team = FantasyTeam(
                league_season_id=league.id,
                external_team_id=imported.external_team_id,
                name=imported.name,
            )
            session.add(team)
            teams[imported.external_team_id] = team
        elif imported.name is not None:
            team.name = imported.name
    session.flush()
    if managed is None:
        managed = ManagedTeam(
            account_id=account.id, team_id=teams[data.managed_external_team_id].id
        )
        session.add(managed)
        session.flush()
    identities = matching_identities(session, data, lock=True)
    # Recheck the same validations under the import transaction.
    rows = preview_rows(data, identities)
    snapshot = RosterSnapshot(
        managed_team_id=managed.id,
        settings_version_id=version.id,
        scope=data.scope,
        source=source,
        source_as_of=data.source_as_of,
        fingerprint=hash_value,
        roster_date=data.roster_date,
        roster_period=data.roster_period,
    )
    session.add(snapshot)
    session.flush()
    for imported in data.teams:
        roster = SnapshotTeam(
            snapshot_id=snapshot.id,
            team_id=teams[imported.external_team_id].id,
            imported_name=imported.name,
            waiver_state=imported.waiver_state.model_dump(mode="json")
            if imported.waiver_state
            else None,
        )
        session.add(roster)
        session.flush()
        for entry in imported.entries:
            identity = identities.get(entry.provider_player_id)
            session.add(
                RosterEntry(
                    snapshot_team_id=roster.id,
                    identity_id=identity.id if identity else None,
                    asset_id_at_import=identity.asset_id if identity else None,
                    provider=namespace(data),
                    asset_type=entry.asset_type.value,
                    provider_player_id=entry.provider_player_id,
                    imported_name=entry.name,
                    slot=entry.slot,
                    slot_kind=entry.slot_kind,
                    slot_index=entry.slot_index,
                    eligible_positions=entry.eligible_positions,
                    status=entry.status,
                )
            )
    attempt(session, managed.id, started, snapshot)
    return ImportResult(
        managed_team_id=managed.id,
        snapshot_id=snapshot.id,
        replayed=False,
        entries=len(rows),
        unresolved=sum(row.resolution == "unresolved" for row in rows),
    )


def apply_snapshot(session, data, source="manual"):
    started = datetime.now(UTC)
    try:
        result = stage_import(session, data, started, source)
        session.commit()
        return result
    except Exception as error:
        session.rollback()
        # Private history exists only if the managed team already exists.
        try:
            managed = managed_lookup(session, data)
            if managed is not None:
                # A competing transaction may have committed this exact file.
                if isinstance(error, (IntegrityError, ProfileConflict)):
                    replay = find_replay(session, managed, fingerprint(data, source))
                    if replay:
                        result = remember_replay(session, managed, replay, started)
                        session.commit()
                        return result
                attempt(session, managed.id, started, source=source)
                session.commit()
        except SQLAlchemyError:
            session.rollback()
        if isinstance(error, IntegrityError):
            raise ProfileConflict(
                "Concurrent or conflicting roster import; retry preview"
            ) from error
        raise


def snapshot_read(session, snapshot):
    count = session.scalar(
        select(func.count())
        .select_from(SnapshotTeam)
        .where(SnapshotTeam.snapshot_id == snapshot.id)
    )
    total, unresolved = snapshot_counts(session, snapshot.id)
    return SnapshotRead(
        id=snapshot.id,
        source=snapshot.source,
        roster_date=snapshot.roster_date,
        roster_period=snapshot.roster_period,
        scope=snapshot.scope,
        source_as_of=utc(snapshot.source_as_of),
        applied_at=utc(snapshot.applied_at),
        settings_version_id=snapshot.settings_version_id,
        roster_count=count,
        entry_count=total,
        unresolved_at_import=unresolved,
    )


def read_snapshot_entries(session, snapshot_id, sport, team_ids):
    query = select(SnapshotTeam.team_id, RosterEntry, ProviderIdentity).outerjoin(
        ProviderIdentity,
        and_(
            ProviderIdentity.provenance != "players API",
            or_(
                ProviderIdentity.id == RosterEntry.identity_id,
                and_(
                    RosterEntry.identity_id.is_(None),
                    ProviderIdentity.provider == RosterEntry.provider,
                    ProviderIdentity.provider_player_id == RosterEntry.provider_player_id,
                    ProviderIdentity.sport == sport,
                    ProviderIdentity.asset_type == RosterEntry.asset_type,
                ),
            ),
        ),
    )
    query = (
        query.join(SnapshotTeam, RosterEntry.snapshot_team_id == SnapshotTeam.id)
        .where(SnapshotTeam.snapshot_id == snapshot_id, SnapshotTeam.team_id.in_(team_ids))
        .order_by(
            case(
                (RosterEntry.slot_kind == "starter", 0),
                (RosterEntry.slot_kind == "bench", 1),
                (RosterEntry.slot_kind == "injured", 2),
                else_=3,
            ),
            RosterEntry.slot,
            RosterEntry.slot_index,
        )
    )
    teams = {team_id: [] for team_id in team_ids}
    for team_id, entry, identity in session.execute(query):
        teams[team_id].append(
            EntryRead(
                id=entry.id,
                provider_player_id=entry.provider_player_id,
                name=entry.imported_name,
                asset_type=entry.asset_type,
                identity_id=identity.id if identity else None,
                asset_id_at_import=entry.asset_id_at_import,
                canonical_id=identity.asset_id if identity else None,
                slot=entry.slot,
                slot_kind=entry.slot_kind,
                slot_index=entry.slot_index,
                eligible_positions=entry.eligible_positions,
                status=entry.status,
            )
        )
    return teams


def read_roster(session, managed_id: UUID, snapshot_id: UUID | None = None):
    managed = session.get(ManagedTeam, managed_id)
    if managed is None:
        raise ProfileNotFound("Managed team not found")
    if snapshot_id:
        snapshot = session.scalar(
            select(RosterSnapshot).where(
                RosterSnapshot.id == snapshot_id, RosterSnapshot.managed_team_id == managed_id
            )
        )
        if snapshot is None:
            raise ProfileNotFound("Roster snapshot not found")
    else:
        snapshot = current_snapshot(session, managed_id)
    latest = session.scalar(
        select(RosterImportAttempt)
        .where(RosterImportAttempt.managed_team_id == managed_id)
        .order_by(RosterImportAttempt.ended_at.desc(), RosterImportAttempt.id.desc())
        .limit(1)
    )
    latest_attempt = (
        AttemptRead(
            status=latest.status,
            source=latest.source,
            ended_at=utc(latest.ended_at),
            error_summary=latest.error_summary,
            replayed=latest.replayed,
        )
        if latest
        else None
    )
    if snapshot is None:
        return RosterRead(
            managed_team_id=managed_id,
            snapshot=None,
            settings_version=None,
            latest_attempt=latest_attempt,
            freshness="unknown",
            ownership_coverage="unknown",
            entries=[],
        )
    league = session.get(LeagueSeason, session.get(FantasyTeam, managed.team_id).league_season_id)
    entries = read_snapshot_entries(session, snapshot.id, league.sport, [managed.team_id])[
        managed.team_id
    ]
    snapshot_team = session.scalar(
        select(SnapshotTeam).where(
            SnapshotTeam.snapshot_id == snapshot.id, SnapshotTeam.team_id == managed.team_id
        )
    )
    age = datetime.now(UTC) - utc(snapshot.source_as_of)
    return RosterRead(
        managed_team_id=managed_id,
        snapshot=snapshot_read(session, snapshot),
        waiver_state=snapshot_team.waiver_state,
        settings_version=settings_view(
            session.get(LeagueSettingsVersion, snapshot.settings_version_id)
        ),
        latest_attempt=latest_attempt,
        freshness="unknown"
        if age.total_seconds() < 0
        else "stale"
        if age > timedelta(days=1)
        else "fresh",
        ownership_coverage="complete_league" if snapshot.scope == "league" else "team_only",
        entries=entries,
    )


def history(session, managed_id, limit, offset):
    if session.get(ManagedTeam, managed_id) is None:
        raise ProfileNotFound("Managed team not found")
    criteria = RosterSnapshot.managed_team_id == managed_id
    total = session.scalar(select(func.count()).select_from(RosterSnapshot).where(criteria))
    rows = session.scalars(
        select(RosterSnapshot)
        .where(criteria)
        .order_by(RosterSnapshot.source_as_of.desc(), RosterSnapshot.id)
        .limit(limit)
        .offset(offset)
    )
    return {
        "items": [snapshot_read(session, row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
