"""Private ESPN league selection and snapshot endpoints."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import StringConstraints, model_validator
from sqlalchemy import select

from app.core.dependencies import Database
from app.players.models import Sport
from app.profiles import roster_service, service
from app.profiles.models import FantasyTeam, LeagueSeason, ManagedTeam, Platform, PlatformAccount
from app.profiles.roster_schemas import ImportPreview, ImportResult
from app.profiles.schemas import Input, Season
from app.profiles.transaction_schemas import TransactionPage
from app.providers import espn_league, espn_transactions
from app.providers.espn_league import EspnError

router = APIRouter(prefix="/espn")
NumericID = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,18}$")]
AccessMode = Literal["public", "private"]


class Discovery(Input):
    league_id: NumericID
    season: Season
    mode: AccessMode = "public"


class Selection(Discovery):
    team_id: NumericID


class AccountDiscovery(Input):
    season: Season
    mode: AccessMode
    league_id: NumericID | None = None
    team_id: NumericID | None = None

    @model_validator(mode="after")
    def check_public_selection(self):
        if self.mode == "public" and not (self.league_id and self.team_id):
            raise ValueError("Select your own public team before discovering related leagues")
        return self


def invoke(operation, *args):
    try:
        return operation(*args)
    except EspnError as error:
        raise HTTPException(error.status, str(error)) from None
    except service.ProfileNotFound as error:
        raise HTTPException(404, str(error)) from None
    except service.ProfileConflict as error:
        raise HTTPException(409, str(error)) from None
    except service.InvalidProfile as error:
        raise HTTPException(422, str(error)) from None


@router.get("/status")
def status(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"private_configured": espn_league.private_configured()}


@router.post("/teams")
def teams(data: Discovery):
    return invoke(espn_league.discover, data)


@router.post("/account-teams")
def account_teams(data: AccountDiscovery, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return invoke(espn_league.account_teams, data)


@router.post("/preview", response_model=ImportPreview)
def preview(data: Selection, session: Database):
    return invoke(lambda: roster_service.preview(session, espn_league.snapshot(data), "espn"))


def existing_managed(session, data):
    query = (
        select(ManagedTeam.id)
        .join(PlatformAccount, ManagedTeam.account_id == PlatformAccount.id)
        .join(FantasyTeam, ManagedTeam.team_id == FantasyTeam.id)
        .join(LeagueSeason, FantasyTeam.league_season_id == LeagueSeason.id)
        .where(
            PlatformAccount.platform == Platform.ESPN,
            LeagueSeason.platform == Platform.ESPN,
            LeagueSeason.sport == Sport.NFL,
            LeagueSeason.external_league_id == data.league_id,
            LeagueSeason.season == data.season,
            FantasyTeam.external_team_id == data.team_id,
        )
    )
    if data.mode == "private":
        try:
            key = espn_league.account_key(data.mode, data.league_id, data.team_id)
        except EspnError:
            return None
        query = query.where(PlatformAccount.external_account_id == key)
    matches = session.scalars(query.limit(2)).all()
    return matches[0] if len(matches) == 1 else None


def synchronize(session, data, managed_id=None, expected=None):
    started = datetime.now(UTC)
    try:
        document = espn_league.snapshot(data, expected)
    except EspnError as error:
        session.rollback()
        existing_id = managed_id or existing_managed(session, data)
        if existing_id is not None:
            roster_service.attempt(
                session, existing_id, started, source="espn", error_summary=str(error)
            )
            session.commit()
        raise
    return roster_service.apply_snapshot(session, document, "espn")


@router.post("/sync", response_model=ImportResult)
def sync(data: Selection, session: Database):
    return invoke(synchronize, session, data)


def saved_selection(session, managed_id):
    team = service.get_managed_team(session, managed_id)
    if team.league.platform != Platform.ESPN or team.league.sport != Sport.NFL:
        raise EspnError("Managed team is not an ESPN NFL team", 422)
    account_key = team.account.external_account_id
    mode = "public"
    if account_key.startswith("owner:") and espn_league.private_configured():
        if espn_league.owner_key(espn_league.credentials()[2]) == account_key:
            mode = "private"
    if not account_key.startswith(("owner:", "public:")):
        raise EspnError("Managed team does not have valid ESPN connection identifiers", 422)
    try:
        data = Selection(
            league_id=team.league.external_league_id,
            season=team.league.season,
            mode=mode,
            team_id=team.team.external_team_id,
        )
    except ValueError:
        raise EspnError(
            "Managed team does not have valid ESPN connection identifiers", 422
        ) from None
    return data, account_key


@router.post("/managed-teams/{managed_id}/sync", response_model=ImportResult)
def refresh(managed_id: UUID, session: Database):
    data, account_key = invoke(saved_selection, session, managed_id)
    return invoke(synchronize, session, data, managed_id, account_key)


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
    data, account_key = saved_selection(session, managed_id)
    return espn_league.availability(data, status, offset, account_key)


@router.get("/managed-teams/{managed_id}/transactions", response_model=TransactionPage)
def transactions(
    managed_id: UUID,
    response: Response,
    session: Database,
    week: Annotated[int, Query(ge=1, le=18)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    selection, expected = invoke(saved_selection, session, managed_id)
    return invoke(espn_transactions.history, session, selection, expected, week, limit, offset)
