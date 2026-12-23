from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request

from app.core.advanced_metrics import KEYS
from app.core.dependencies import Database, HistoryWindow
from app.core.dependencies import NflSeason as Season
from app.core.game_research import Filters
from app.core.research_schemas import GameHistory, LeaderPage
from app.nfl import service
from app.nfl.opportunity import SHARES
from app.nfl.provider import METRICS

router = APIRouter(prefix="/nfl", tags=["NFL research"])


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


@router.get("/players", response_model=LeaderPage, response_model_exclude_unset=True)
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


@router.get(
    "/players/{gsis_id}/games", response_model=GameHistory, response_model_exclude_unset=True
)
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
