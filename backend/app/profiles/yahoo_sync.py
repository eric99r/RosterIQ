"""Yahoo NBA account authorization and roster synchronization routes."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.dependencies import Database
from app.players.models import Sport
from app.profiles import roster_service, service, yahoo_auth
from app.profiles.lineup_schemas import DatedLineup
from app.profiles.models import FantasyTeam, LeagueSeason, ManagedTeam, Platform
from app.profiles.roster_schemas import ImportPreview, ImportResult
from app.profiles.schemas import Input, Season
from app.profiles.scoreboard_schemas import Scoreboard
from app.profiles.transaction_schemas import RecentTransactions
from app.providers import yahoo_league, yahoo_scoreboard, yahoo_transactions
from app.providers.yahoo import YahooError

router = APIRouter(prefix="/yahoo")
LeagueKey = Annotated[
    str, StringConstraints(pattern="^" + yahoo_league.LEAGUE_KEY + "$", max_length=80)
]
TeamKey = Annotated[
    str, StringConstraints(pattern="^" + yahoo_league.TEAM_KEY + "$", max_length=100)
]


class Discovery(Input):
    account_id: UUID
    season: Season


class Selection(Discovery):
    league_key: LeagueKey
    team_key: TeamKey
    roster_date: date | None = None


def invoke(operation, *args):
    try:
        return operation(*args)
    except YahooError as error:
        raise HTTPException(error.status, str(error)) from None
    except service.ProfileNotFound as error:
        raise HTTPException(404, str(error)) from None
    except service.ProfileConflict as error:
        raise HTTPException(409, str(error)) from None
    except service.InvalidProfile as error:
        raise HTTPException(422, str(error)) from None


@router.get("/status")
def status(session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return yahoo_auth.status(session)


@router.post("/authorize")
def authorize(session: Database, response: Response):
    url, state, secure = invoke(yahoo_auth.begin, session)
    response.set_cookie(
        yahoo_auth.STATE_COOKIE,
        state,
        max_age=yahoo_auth.STATE_SECONDS,
        path=yahoo_auth.CALLBACK,
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"authorization_url": url}


@router.get("/callback", include_in_schema=False)
def callback(request: Request, session: Database):
    state = request.query_params.get("state")
    code = request.query_params.get("code")
    outcome = "connected"
    try:
        yahoo_auth.consume_state(session, state, request.cookies.get(yahoo_auth.STATE_COOKIE))
        if request.query_params.get("error") or not code:
            outcome = "denied"
        elif len(code) > 4096:
            outcome = "failed"
        else:
            yahoo_auth.complete(session, code)
    except YahooError as error:
        session.rollback()
        outcome = {400: "invalid_state", 403: "access_denied", 429: "rate_limited"}.get(
            error.status, "failed"
        )
    except SQLAlchemyError:
        session.rollback()
        outcome = "failed"
    response = RedirectResponse(
        f"/?yahoo={outcome}#teams",
        status_code=303,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
    response.delete_cookie(yahoo_auth.STATE_COOKIE, path=yahoo_auth.CALLBACK)
    return response


@router.post("/accounts/{account_id}/disconnect", status_code=204)
def disconnect(account_id: UUID, session: Database):
    yahoo_auth.disconnect(session, account_id)


@router.post("/teams")
def discover(data: Discovery, session: Database):
    def load():
        guid, get = yahoo_auth.client(session, data.account_id)
        return yahoo_league.discover(get, guid, data.season)

    return invoke(load)


def snapshot(session, data):
    guid, get = yahoo_auth.client(session, data.account_id)
    return yahoo_league.snapshot(get, guid, data)


@router.post("/preview", response_model=ImportPreview)
def preview(data: Selection, session: Database):
    return invoke(lambda: roster_service.preview(session, snapshot(session, data), "yahoo"))


def existing_managed(session, data):
    return session.scalar(
        select(ManagedTeam)
        .join(FantasyTeam, ManagedTeam.team_id == FantasyTeam.id)
        .join(LeagueSeason, FantasyTeam.league_season_id == LeagueSeason.id)
        .where(
            ManagedTeam.account_id == data.account_id,
            LeagueSeason.platform == Platform.YAHOO,
            LeagueSeason.sport == Sport.NBA,
            LeagueSeason.external_league_id == data.league_key,
            LeagueSeason.season == data.season,
            FantasyTeam.external_team_id == data.team_key,
        )
    )


def synchronize(session, data):
    started = datetime.now(UTC)
    try:
        document = snapshot(session, data)
    except YahooError as error:
        session.rollback()
        managed = existing_managed(session, data)
        if managed is not None:
            roster_service.attempt(
                session, managed.id, started, source="yahoo", error_summary=str(error)
            )
            session.commit()
        raise
    return roster_service.apply_snapshot(session, document, "yahoo")


@router.post("/sync", response_model=ImportResult)
def sync(data: Selection, session: Database):
    return invoke(synchronize, session, data)


def saved_selection(session, managed_id):
    team = service.get_managed_team(session, managed_id)
    if team.league.platform != Platform.YAHOO or team.league.sport != Sport.NBA:
        raise YahooError("Managed team is not a Yahoo NBA team", 422)
    try:
        return Selection(
            account_id=team.account.id,
            league_key=team.league.external_league_id,
            team_key=team.team.external_team_id,
            season=team.league.season,
        )
    except ValueError:
        raise YahooError("Managed team does not have valid Yahoo resource keys", 422) from None


@router.post("/managed-teams/{managed_id}/sync", response_model=ImportResult)
def refresh(managed_id: UUID, session: Database):
    return invoke(lambda: synchronize(session, saved_selection(session, managed_id)))


@router.get("/managed-teams/{managed_id}/availability")
def available(
    managed_id: UUID,
    session: Database,
    response: Response,
    status: Literal["FA", "W"] = "FA",
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(read_availability, session, managed_id, status, offset)


def read_availability(session, managed_id, status, offset):
    data = saved_selection(session, managed_id)
    guid, get = yahoo_auth.client(session, data.account_id)
    yahoo_league.managed_team(get, guid, data.league_key, data.team_key, data.season)
    return yahoo_league.availability(get, data.league_key, status, offset)


@router.get("/managed-teams/{managed_id}/transactions", response_model=RecentTransactions)
def transactions(managed_id: UUID, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return invoke(read_transactions, session, managed_id)


def read_transactions(session, managed_id):
    data = saved_selection(session, managed_id)
    yahoo_league.require(data.team_key.rsplit(".t.", 1)[0] == data.league_key)
    guid, get = yahoo_auth.client(session, data.account_id)
    yahoo_league.managed_team(get, guid, data.league_key, data.team_key, data.season)
    return yahoo_transactions.history(get, data)


@router.get("/managed-teams/{managed_id}/lineup", response_model=DatedLineup)
def lineup(managed_id: UUID, session: Database, response: Response, lineup_date: date):
    response.headers["Cache-Control"] = "no-store"
    return invoke(read_lineup, session, managed_id, lineup_date)


def read_lineup(session, managed_id, lineup_date):
    data = saved_selection(session, managed_id)
    yahoo_league.require(data.team_key.rsplit(".t.", 1)[0] == data.league_key)
    if not date(data.season, 7, 1) <= lineup_date < date(data.season + 1, 7, 1):
        raise service.InvalidProfile("Choose a lineup date within the saved NBA season")
    guid, get = yahoo_auth.client(session, data.account_id)
    yahoo_league.managed_team(get, guid, data.league_key, data.team_key, data.season)
    return yahoo_league.dated_lineup(get, data.league_key, data.team_key, lineup_date)


@router.get("/managed-teams/{managed_id}/scoreboard", response_model=Scoreboard)
def scoreboard(
    managed_id: UUID,
    session: Database,
    response: Response,
    week: Annotated[int | None, Query(ge=1, le=60)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    return invoke(read_scoreboard, session, managed_id, week)


def read_scoreboard(session, managed_id, week):
    data = saved_selection(session, managed_id)
    yahoo_league.require(data.team_key.rsplit(".t.", 1)[0] == data.league_key)
    league = service.get_managed_team(session, managed_id).league
    settings = league.current_settings.settings
    if not yahoo_scoreboard.standard_categories(settings):
        raise YahooError("Scoreboard import requires saved standard nine-category settings", 422)
    guid, get = yahoo_auth.client(session, data.account_id)
    yahoo_league.managed_team(get, guid, data.league_key, data.team_key, data.season)
    page, opponent_key = yahoo_scoreboard.scoreboard(get, data, week)
    if opponent_key is not None:
        page.opponent_team_id = session.scalar(
            select(FantasyTeam.id).where(
                FantasyTeam.league_season_id == league.id,
                FantasyTeam.external_team_id == opponent_key,
            )
        )
    return page
