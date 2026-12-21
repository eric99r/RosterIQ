from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.advanced_metrics import KEYS
from app.core.config import get_settings
from app.core.game_research import Filters
from app.db import get_session
from app.nfl import service
from app.nfl.aggregation import Window, WindowName
from app.nfl.opportunity import SHARES
from app.nfl.provider import METRICS

router = APIRouter(prefix="/nfl", tags=["NFL research"])
Database = Annotated[Session, Depends(get_session)]


def selected_season(season: Annotated[int | None, Query(ge=2023, le=2100)] = None):
    value = season if season is not None else get_settings().nfl_season
    if value > get_settings().nfl_season:
        raise HTTPException(422, "Season is not yet supported")
    return value


Season = Annotated[int, Depends(selected_season)]


def selected_window(
    window: WindowName = "season",
    date_from: date | None = None,
    date_to: date | None = None,
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Start date must not be after end date")
    return Window(window, date_from, date_to)


HistoryWindow = Annotated[Window, Depends(selected_window)]


@router.get("/status")
def status(session: Database, season: Season):
    return service.status(session, season)


@router.post("/refresh")
def refresh(
    request: Request, season: Season, x_rosteriq_refresh: Annotated[str | None, Header()] = None
):
    if x_rosteriq_refresh != "1":
        raise HTTPException(400, "Refresh requires the application request header")
    try:
        return service.refresh(request.app.state.session_factory, season)
    except service.RefreshBusy:
        raise HTTPException(409, "A refresh is already running. Try again shortly.") from None
    except service.RefreshCooldown:
        raise HTTPException(
            429, "Please wait one minute between refresh attempts.", headers={"Retry-After": "60"}
        ) from None
    except service.RefreshFailed:
        raise HTTPException(503, "Refresh failed. Previous data is retained.") from None


@router.get("/players")
def players(
    session: Database,
    season: Season,
    history: HistoryWindow,
    season_type: Literal["REG", "POST"] = "REG",
    q: Annotated[str, Query(max_length=150)] = "",
    position: Annotated[str, Query(max_length=10)] = "",
    sort: str = "fantasy_points_ppr",
    direction: Literal["asc", "desc"] = "desc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    basis: Literal["totals", "averages"] = "totals",
):
    if sort not in (*METRICS, *SHARES, *KEYS["NFL"], "name"):
        raise HTTPException(422, "Unknown sort metric")
    return service.summaries(
        session,
        season,
        season_type,
        q.strip(),
        position,
        sort,
        direction,
        limit,
        offset,
        history,
        basis,
    )


@router.get("/players/{gsis_id}/games")
def games(
    gsis_id: str,
    session: Database,
    season: Season,
    history: HistoryWindow,
    filters: Filters,
    season_type: Literal["REG", "POST"] = "REG",
):
    result = service.game_logs(session, gsis_id, season, season_type, history, filters)
    if result is None:
        raise HTTPException(404, "NFL statistical player not found")
    return result


@router.get("/catalog/{player_id}")
def catalog(player_id: UUID, session: Database):
    result = service.catalog_link(session, player_id)
    if result is None:
        raise HTTPException(404, "Player not found")
    return result
