from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.core.dependencies import Database
from app.players.models import Sport
from app.profiles import service
from app.profiles.models import Platform, PlatformAccount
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
)

router = APIRouter(prefix="/profiles", tags=["fantasy profiles"])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
SeasonFilter = Annotated[int | None, Query(ge=1900, le=2100)]


def invoke(operation, *args):
    try:
        return operation(*args)
    except service.ProfileNotFound as error:
        raise HTTPException(404, str(error)) from error
    except service.ProfileConflict as error:
        raise HTTPException(409, str(error)) from error
    except service.InvalidProfile as error:
        raise HTTPException(422, str(error)) from error


@router.post("/accounts", response_model=AccountRead, status_code=status.HTTP_201_CREATED)
def create_account(data: AccountCreate, response: Response, session: Database):
    account = invoke(service.create_account, session, data)
    response.headers["Location"] = f"/api/v1/profiles/accounts/{account.id}"
    return account


@router.get("/accounts", response_model=Page[AccountRead])
def accounts(
    session: Database, platform: Platform | None = None, limit: Limit = 20, offset: Offset = 0
):
    return service.list_accounts(session, platform, limit, offset)


@router.get("/accounts/{account_id}", response_model=AccountRead)
def account(account_id: UUID, session: Database):
    return invoke(service.require, session, PlatformAccount, account_id)


@router.post("/league-seasons", response_model=LeagueRead, status_code=status.HTTP_201_CREATED)
def create_league(data: LeagueCreate, response: Response, session: Database):
    league = invoke(service.create_league, session, data)
    response.headers["Location"] = f"/api/v1/profiles/league-seasons/{league.id}"
    return league


@router.get("/league-seasons", response_model=Page[LeagueRead])
def leagues(
    session: Database,
    platform: Platform | None = None,
    sport: Sport | None = None,
    season: SeasonFilter = None,
    limit: Limit = 20,
    offset: Offset = 0,
):
    return service.list_leagues(session, platform, sport, season, limit, offset)


@router.get("/league-seasons/{league_id}", response_model=LeagueRead)
def league(league_id: UUID, session: Database):
    return invoke(service.get_league, session, league_id)


@router.post(
    "/league-seasons/{league_id}/settings",
    response_model=SettingsVersionRead,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": SettingsVersionRead}},
)
def publish_settings(league_id: UUID, data: LeagueSettings, response: Response, session: Database):
    version, created = invoke(service.update_settings, session, league_id, data)
    response.status_code = 201 if created else 200
    response.headers["Location"] = (
        f"/api/v1/profiles/league-seasons/{league_id}/settings/{version.version}"
    )
    return version


@router.get("/league-seasons/{league_id}/settings", response_model=Page[SettingsVersionRead])
def settings_history(league_id: UUID, session: Database, limit: Limit = 20, offset: Offset = 0):
    return invoke(service.list_settings, session, league_id, limit, offset)


@router.get("/league-seasons/{league_id}/settings/{version}", response_model=SettingsVersionRead)
def settings_version(league_id: UUID, version: int, session: Database):
    return invoke(service.get_settings_version, session, league_id, version)


@router.post("/managed-teams", response_model=ManagedTeamRead, status_code=status.HTTP_201_CREATED)
def create_managed_team(data: ManagedTeamCreate, response: Response, session: Database):
    team = invoke(service.create_managed_team, session, data)
    response.headers["Location"] = f"/api/v1/profiles/managed-teams/{team.id}"
    return team


@router.get("/managed-teams", response_model=Page[ManagedTeamRead])
def managed_teams(
    session: Database,
    account_id: UUID | None = None,
    league_season_id: UUID | None = None,
    platform: Platform | None = None,
    sport: Sport | None = None,
    season: SeasonFilter = None,
    limit: Limit = 20,
    offset: Offset = 0,
):
    return service.list_managed_teams(
        session, account_id, league_season_id, platform, sport, season, limit, offset
    )


@router.get("/managed-teams/{managed_id}", response_model=ManagedTeamRead)
def managed_team(managed_id: UUID, session: Database):
    return invoke(service.get_managed_team, session, managed_id)
