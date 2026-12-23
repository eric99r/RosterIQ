"""Profile persistence and versioning. The service owns write transactions."""

from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.profiles.models import (
    FantasyTeam,
    LeagueSeason,
    LeagueSettingsVersion,
    ManagedTeam,
    PlatformAccount,
)
from app.profiles.schemas import (
    AccountCreate,
    AccountRead,
    LeagueCreate,
    LeagueRead,
    LeagueSettings,
    ManagedTeamCreate,
    ManagedTeamRead,
    Page,
    SettingsVersionRead,
    TeamRead,
)


class ProfileNotFound(ValueError):
    pass


class ProfileConflict(ValueError):
    pass


class InvalidProfile(ValueError):
    pass


PROFILE_UNIQUES = {
    "uq_platform_account",
    "uq_league_season",
    "uq_league_settings_version",
    "uq_fantasy_team",
    "uq_managed_team",
}


@contextmanager
def profile_write(session: Session, message: str):
    try:
        yield
        session.commit()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        if constraint in PROFILE_UNIQUES or (
            session.get_bind().dialect.name == "sqlite"
            and str(error.orig).startswith("UNIQUE constraint failed:")
        ):
            raise ProfileConflict(message) from error
        raise
    except Exception:
        session.rollback()
        raise


def require(session, model, key):
    row = session.get(model, key)
    if row is None:
        raise ProfileNotFound("Profile record not found")
    return row


def locked_league(session, league_id):
    league = session.scalar(
        select(LeagueSeason).where(LeagueSeason.id == league_id).with_for_update()
    )
    if league is None:
        raise ProfileNotFound("League season not found")
    return league


def settings_view(row):
    settings = LeagueSettings.model_validate(row.settings)
    missing = settings.missing_settings()
    return SettingsVersionRead(
        id=row.id,
        league_season_id=row.league_season_id,
        version=row.version,
        settings=settings,
        created_at=row.created_at,
        configuration_complete=not missing,
        missing_settings=missing,
    )


def league_view(league, version):
    return LeagueRead(
        id=league.id,
        platform=league.platform,
        sport=league.sport,
        external_league_id=league.external_league_id,
        season=league.season,
        name=league.name,
        created_at=league.created_at,
        current_settings=settings_view(version),
    )


def current_settings_condition():
    latest = (
        select(func.max(LeagueSettingsVersion.version))
        .where(LeagueSettingsVersion.league_season_id == LeagueSeason.id)
        .correlate(LeagueSeason)
        .scalar_subquery()
    )
    return (LeagueSettingsVersion.league_season_id == LeagueSeason.id) & (
        LeagueSettingsVersion.version == latest
    )


def account_query():
    return select(PlatformAccount)


def league_query():
    return select(LeagueSeason, LeagueSettingsVersion).join(
        LeagueSettingsVersion, current_settings_condition()
    )


def managed_query():
    return (
        select(ManagedTeam, PlatformAccount, FantasyTeam, LeagueSeason, LeagueSettingsVersion)
        .select_from(ManagedTeam)
        .join(PlatformAccount, ManagedTeam.account_id == PlatformAccount.id)
        .join(FantasyTeam, ManagedTeam.team_id == FantasyTeam.id)
        .join(LeagueSeason, FantasyTeam.league_season_id == LeagueSeason.id)
        .join(LeagueSettingsVersion, current_settings_condition())
    )


def managed_view(managed, account, team, league, version):
    return ManagedTeamRead(
        id=managed.id,
        created_at=managed.created_at,
        account=AccountRead.model_validate(account),
        team=TeamRead.model_validate(team),
        league=league_view(league, version),
    )


def page(session, query, order, limit: int, offset: int, convert):
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(*order).limit(limit).offset(offset)).all()
    return Page(items=[convert(*row) for row in rows], total=total, limit=limit, offset=offset)


def create_account(session, data: AccountCreate):
    account = PlatformAccount(**data.model_dump())
    with profile_write(session, "Platform account already exists"):
        session.add(account)
    return account


def list_accounts(session, platform, limit, offset):
    query = account_query()
    if platform is not None:
        query = query.where(PlatformAccount.platform == platform)
    return page(
        session,
        query,
        (PlatformAccount.created_at, PlatformAccount.id),
        limit,
        offset,
        AccountRead.model_validate,
    )


def create_league(session, data: LeagueCreate):
    league = LeagueSeason(**data.model_dump(exclude={"settings"}))
    with profile_write(session, "League season already exists"):
        session.add(league)
        session.flush()
        version = LeagueSettingsVersion(
            league_season_id=league.id, version=1, settings=data.settings.model_dump(mode="json")
        )
        session.add(version)
    return league_view(league, version)


def get_league(session, league_id):
    row = session.execute(league_query().where(LeagueSeason.id == league_id)).one_or_none()
    if row is None:
        raise ProfileNotFound("League season not found")
    return league_view(*row)


def league_filters(query, platform, sport, season):
    for column, value in (
        (LeagueSeason.platform, platform),
        (LeagueSeason.sport, sport),
        (LeagueSeason.season, season),
    ):
        if value is not None:
            query = query.where(column == value)
    return query


def list_leagues(session, platform, sport, season, limit, offset):
    query = league_filters(league_query(), platform, sport, season)
    return page(
        session, query, (LeagueSeason.season.desc(), LeagueSeason.id), limit, offset, league_view
    )


def update_settings(session, league_id: UUID, settings: LeagueSettings):
    league = locked_league(session, league_id)
    try:
        settings.validate_sport(league.sport)
    except ValueError as error:
        raise InvalidProfile(str(error)) from error
    current = session.scalar(
        select(LeagueSettingsVersion)
        .where(LeagueSettingsVersion.league_season_id == league_id)
        .order_by(LeagueSettingsVersion.version.desc())
        .limit(1)
    )
    document = settings.model_dump(mode="json")
    if current.settings == document:
        result = settings_view(current)
        session.rollback()  # Release the parent lock without creating a new snapshot.
        return result, False
    version = LeagueSettingsVersion(
        league_season_id=league.id, version=current.version + 1, settings=document
    )
    with profile_write(session, "Settings version already exists"):
        session.add(version)
    return settings_view(version), True


def list_settings(session, league_id, limit, offset):
    require(session, LeagueSeason, league_id)
    query = select(LeagueSettingsVersion).where(LeagueSettingsVersion.league_season_id == league_id)
    return page(
        session, query, (LeagueSettingsVersion.version.desc(),), limit, offset, settings_view
    )


def get_settings_version(session, league_id, version):
    row = session.scalar(
        select(LeagueSettingsVersion).where(
            LeagueSettingsVersion.league_season_id == league_id,
            LeagueSettingsVersion.version == version,
        )
    )
    if row is None:
        raise ProfileNotFound("Settings version not found")
    return settings_view(row)


def create_managed_team(session, data: ManagedTeamCreate):
    with profile_write(session, "Account already manages this fantasy team"):
        account = require(session, PlatformAccount, data.account_id)
        league = locked_league(session, data.league_season_id)
        if account.platform != league.platform:
            raise InvalidProfile("Account platform must match the league platform")
        team = session.scalar(
            select(FantasyTeam).where(
                FantasyTeam.league_season_id == league.id,
                FantasyTeam.external_team_id == data.external_team_id,
            )
        )
        if team is None:
            team = FantasyTeam(
                league_season_id=league.id, external_team_id=data.external_team_id, name=data.name
            )
            session.add(team)
            session.flush()
        elif data.name is not None and team.name is not None and team.name != data.name:
            raise ProfileConflict("Fantasy team already exists with a different name")
        elif team.name is None and data.name is not None:
            team.name = data.name
        managed = ManagedTeam(account_id=account.id, team_id=team.id)
        session.add(managed)
    return get_managed_team(session, managed.id)


def get_managed_team(session, managed_id):
    row = session.execute(managed_query().where(ManagedTeam.id == managed_id)).one_or_none()
    if row is None:
        raise ProfileNotFound("Managed team not found")
    return managed_view(*row)


def list_managed_teams(session, account_id, league_id, platform, sport, season, limit, offset):
    query = league_filters(managed_query(), platform, sport, season)
    if account_id is not None:
        query = query.where(ManagedTeam.account_id == account_id)
    if league_id is not None:
        query = query.where(LeagueSeason.id == league_id)
    return page(
        session, query, (ManagedTeam.created_at, ManagedTeam.id), limit, offset, managed_view
    )
