from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.core.dependencies import Database
from app.players.models import Sport
from app.profiles import (
    espn_sync,
    roster_service,
    service,
    sleeper_sync,
    yahoo_sync,
)
from app.profiles.comparison import baseline, replacements, starts, trades, waivers
from app.profiles.comparison import service as comparison_service
from app.profiles.comparison.baseline_schemas import MatchupBaseline
from app.profiles.comparison.schemas import AddDropComparison, ReplacementPage, WaiverPage
from app.profiles.comparison.start_schemas import StartEstimate
from app.profiles.comparison.trade_schemas import TradePage
from app.profiles.historical import service as scoring_service
from app.profiles.historical.schemas import HistoricalScoring
from app.profiles.models import Platform, PlatformAccount
from app.profiles.research import category_strategy
from app.profiles.research import service as research_service
from app.profiles.research.schemas import CategoryStrategy, ResearchContext
from app.profiles.roster_schemas import (
    ImportPreview,
    ImportResult,
    RosterImport,
    RosterRead,
    SnapshotRead,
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
)

router = APIRouter(prefix="/profiles", tags=["fantasy profiles"])
router.include_router(sleeper_sync.router)
router.include_router(yahoo_sync.router)
router.include_router(espn_sync.router)
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
SeasonFilter = Annotated[int | None, Query(ge=1900, le=2100)]
AvailabilityOffset = Annotated[int, Query(ge=0, le=10000, multiple_of=25)]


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


@router.post("/roster-imports/preview", response_model=ImportPreview)
def preview_roster(data: RosterImport, session: Database):
    return invoke(roster_service.preview, session, data)


@router.post(
    "/roster-imports/apply",
    response_model=ImportResult,
    status_code=201,
    responses={200: {"model": ImportResult}},
)
def apply_roster(data: RosterImport, response: Response, session: Database):
    result = invoke(roster_service.apply_snapshot, session, data)
    response.status_code = 200 if result.replayed else 201
    response.headers["Location"] = f"/api/v1/profiles/managed-teams/{result.managed_team_id}/roster"
    return result


@router.get("/managed-teams/{managed_id}/roster", response_model=RosterRead)
def roster(managed_id: UUID, session: Database):
    return invoke(roster_service.read_roster, session, managed_id)


@router.get("/managed-teams/{managed_id}/historical-scoring", response_model=HistoricalScoring)
def historical_scoring(
    managed_id: UUID,
    asset_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID | None = None,
    season_type: Literal["REG", "POST"] = "REG",
    date_from: date | None = None,
    date_to: date | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(
        scoring_service.historical_scoring,
        session,
        managed_id,
        asset_id,
        snapshot_id,
        season_type,
        date_from,
        date_to,
    )


@router.get("/managed-teams/{managed_id}/category-strategy", response_model=CategoryStrategy)
def nba_category_strategy(
    managed_id: UUID, session: Database, response: Response, snapshot_id: UUID
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(category_strategy.read_strategy, session, managed_id, snapshot_id)


@router.get("/managed-teams/{managed_id}/research-context", response_model=ResearchContext)
def research_context(
    managed_id: UUID,
    session: Database,
    response: Response,
    availability_offset: AvailabilityOffset | None = None,
    snapshot_id: UUID | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(
        research_service.read_context, session, managed_id, availability_offset, snapshot_id
    )


@router.get("/managed-teams/{managed_id}/add-drop-comparison", response_model=AddDropComparison)
def add_drop_comparison(
    managed_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID,
    add_id: UUID,
    drop_id: UUID,
    availability_offset: AvailabilityOffset = 0,
    date_from: date | None = None,
    date_to: date | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(
        comparison_service.preview,
        session,
        managed_id,
        snapshot_id,
        add_id,
        drop_id,
        availability_offset,
        date_from,
        date_to,
    )


@router.get("/managed-teams/{managed_id}/waiver-board", response_model=WaiverPage)
def waiver_board(
    managed_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID,
    availability_offset: AvailabilityOffset = 0,
    priority: Annotated[list[str] | None, Query(max_length=30)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(waivers.rank, session, managed_id, snapshot_id, availability_offset, priority)


@router.get("/managed-teams/{managed_id}/replacement-rankings", response_model=ReplacementPage)
def replacement_rankings(
    managed_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID,
    drop_id: UUID,
    availability_offset: AvailabilityOffset = 0,
    priority: Annotated[list[str] | None, Query(max_length=30)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(
        replacements.rank,
        session,
        managed_id,
        snapshot_id,
        drop_id,
        availability_offset,
        priority,
        date_from,
        date_to,
    )


@router.get("/managed-teams/{managed_id}/start-estimate", response_model=StartEstimate)
def start_estimate(
    managed_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID,
    add_id: UUID,
    drop_id: UUID,
    date_from: date,
    date_to: date,
    availability_offset: AvailabilityOffset = 0,
    available_on: date | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(
        starts.estimate,
        session,
        managed_id,
        snapshot_id,
        add_id,
        drop_id,
        availability_offset,
        date_from,
        date_to,
        available_on,
    )


@router.get("/managed-teams/{managed_id}/matchup-baseline", response_model=MatchupBaseline)
def matchup_baseline(
    managed_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID,
    opponent_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    drop_id: UUID | None = None,
    available_on: date | None = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(
        baseline.estimate,
        session,
        managed_id,
        snapshot_id,
        opponent_id,
        date_from,
        date_to,
        drop_id,
        available_on,
    )


@router.get("/managed-teams/{managed_id}/trade-suggestions", response_model=TradePage)
def trade_suggestions(
    managed_id: UUID,
    session: Database,
    response: Response,
    snapshot_id: UUID,
    partner_id: UUID | None = None,
    priority: Annotated[list[str] | None, Query(max_length=30)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(trades.suggest, session, managed_id, snapshot_id, partner_id, priority)


@router.get("/managed-teams/{managed_id}/roster/snapshots", response_model=Page[SnapshotRead])
def roster_history(managed_id: UUID, session: Database, limit: Limit = 20, offset: Offset = 0):
    return invoke(roster_service.history, session, managed_id, limit, offset)


@router.get("/managed-teams/{managed_id}/roster/snapshots/{snapshot_id}", response_model=RosterRead)
def roster_snapshot(managed_id: UUID, snapshot_id: UUID, session: Database):
    return invoke(roster_service.read_roster, session, managed_id, snapshot_id)
