"""Private Sleeper discovery and synchronization through the snapshot service."""

from datetime import UTC, datetime
from typing import Annotated, Self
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
from app.providers import sleeper_league, sleeper_transactions

NumericID = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,30}$")]
UserKey = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_.-]{1,100}$")
]
router = APIRouter(prefix="/sleeper")


class Discovery(Input):
    user: UserKey | None = None
    league_id: NumericID | None = None
    season: Season

    @model_validator(mode="after")
    def check_lookup(self) -> Self:
        if not self.user and not self.league_id:
            raise ValueError("Enter a Sleeper username, user ID or league ID")
        if self.user in (".", ".."):
            raise ValueError("Invalid Sleeper username")
        return self


class TeamLookup(Input):
    league_id: NumericID
    season: Season
    user_id: NumericID | None = None


class Selection(TeamLookup):
    user_id: NumericID
    roster_id: NumericID


def invoke(operation, *args):
    try:
        return operation(*args)
    except sleeper_league.SleeperError as error:
        raise HTTPException(error.status, str(error)) from None
    except service.ProfileNotFound as error:
        raise HTTPException(404, str(error)) from None
    except service.ProfileConflict as error:
        raise HTTPException(409, str(error)) from None
    except service.InvalidProfile as error:
        raise HTTPException(422, str(error)) from None


@router.post("/leagues")
def leagues(data: Discovery):
    return invoke(sleeper_league.discover, data)


@router.post("/teams")
def teams(data: TeamLookup):
    return invoke(sleeper_league.team_choices, data)


@router.post("/preview", response_model=ImportPreview)
def preview(data: Selection, session: Database):
    return invoke(
        lambda: roster_service.preview(session, sleeper_league.snapshot(session, data), "sleeper")
    )


def existing_managed(session, data):
    return session.scalar(
        select(ManagedTeam)
        .join(PlatformAccount, ManagedTeam.account_id == PlatformAccount.id)
        .join(FantasyTeam, ManagedTeam.team_id == FantasyTeam.id)
        .join(LeagueSeason, FantasyTeam.league_season_id == LeagueSeason.id)
        .where(
            PlatformAccount.platform == Platform.SLEEPER,
            PlatformAccount.external_account_id == data.user_id,
            LeagueSeason.platform == Platform.SLEEPER,
            LeagueSeason.sport == Sport.NFL,
            LeagueSeason.external_league_id == data.league_id,
            LeagueSeason.season == data.season,
            FantasyTeam.external_team_id == data.roster_id,
        )
    )


def synchronize(session, data):
    started = datetime.now(UTC)
    try:
        snapshot = sleeper_league.snapshot(session, data)
    except sleeper_league.SleeperError as error:
        managed = existing_managed(session, data)
        if managed is not None:
            roster_service.attempt(
                session, managed.id, started, source="sleeper", error_summary=str(error)
            )
            session.commit()
        raise
    return roster_service.apply_snapshot(session, snapshot, "sleeper")


@router.post("/sync", response_model=ImportResult)
def sync(data: Selection, session: Database):
    return invoke(synchronize, session, data)


def saved_selection(session, managed_id):
    team = invoke(service.get_managed_team, session, managed_id)
    if team.league.platform != Platform.SLEEPER or team.league.sport != Sport.NFL:
        raise HTTPException(422, "Managed team is not a Sleeper NFL team")
    try:
        return Selection(
            league_id=team.league.external_league_id,
            season=team.league.season,
            user_id=team.account.external_account_id,
            roster_id=team.team.external_team_id,
        )
    except ValueError:
        raise HTTPException(422, "Managed team does not have valid Sleeper IDs") from None


@router.post("/managed-teams/{managed_id}/sync", response_model=ImportResult)
def refresh(managed_id: UUID, session: Database):
    return invoke(synchronize, session, saved_selection(session, managed_id))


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
    return invoke(
        sleeper_transactions.history,
        session,
        saved_selection(session, managed_id),
        week,
        limit,
        offset,
    )
