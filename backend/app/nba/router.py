from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from app.core.advanced_metrics import KEYS
from app.core.config import get_settings
from app.core.dependencies import Database, HistoryWindow
from app.core.game_research import Filters
from app.core.research_schemas import GameHistory, LeaderPage
from app.nba import service
from app.nba.provider import METRICS

router = APIRouter(prefix="/nba", tags=["NBA research"])


def selected_season(season: int | None = None):
    value = season if season is not None else get_settings().nba_season
    if value not in service.seasons():
        raise HTTPException(422, "NBA season is outside the supported history window")
    return value


Season = Annotated[int, Depends(selected_season)]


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
        raise HTTPException(409, "A refresh is already running") from None
    except service.RefreshCooldown:
        raise HTTPException(
            429, "Wait one minute between refresh attempts", headers={"Retry-After": "60"}
        ) from None
    except service.RefreshFailed:
        raise HTTPException(503, "Refresh failed. Previous data is retained.") from None


@router.get("/players", response_model=LeaderPage, response_model_exclude_unset=True)
def players(
    session: Database,
    season: Season,
    history: HistoryWindow,
    season_type: Literal["REG", "POST"] = "REG",
    q: Annotated[str, Query(max_length=150)] = "",
    position: Annotated[str, Query(max_length=10)] = "",
    sort: str = "fantasy_points",
    direction: Literal["asc", "desc"] = "desc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    basis: Literal["totals", "averages"] = "averages",
):
    if sort not in (*METRICS, *KEYS["NBA"], "name", "fantasy_points"):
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


@router.get(
    "/players/{espn_id}/games", response_model=GameHistory, response_model_exclude_unset=True
)
def games(
    espn_id: str,
    session: Database,
    season: Season,
    history: HistoryWindow,
    filters: Filters,
    season_type: Literal["REG", "POST"] = "REG",
):
    result = service.game_logs(session, espn_id, season, season_type, history, filters)
    if result is None:
        raise HTTPException(404, "NBA statistical player not found")
    return result
