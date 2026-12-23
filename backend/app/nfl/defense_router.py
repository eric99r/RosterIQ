from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request

from app.core.advanced_metrics import KEYS
from app.core.dependencies import Database, HistoryWindow
from app.core.dependencies import NflSeason as Season
from app.core.game_research import Filters
from app.core.research_schemas import GameHistory, LeaderPage
from app.nfl import defense_provider
from app.nfl import defense_service as service

router = APIRouter(prefix="/nfl/defenses", tags=["NFL team defenses"])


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
        raise HTTPException(409, "An NFL refresh is already running") from None
    except service.RefreshCooldown:
        raise HTTPException(429, "Wait one minute between refresh attempts") from None
    except service.RefreshFailed:
        raise HTTPException(503, "Refresh failed. Previous data is retained.") from None


@router.get("", response_model=LeaderPage, response_model_exclude_unset=True)
def units(
    session: Database,
    season: Season,
    history: HistoryWindow,
    season_type: Literal["REG", "POST"] = "REG",
    q: Annotated[str, Query(max_length=150)] = "",
    sort: str = "sacks",
    direction: Literal["asc", "desc"] = "desc",
    basis: Literal["totals", "averages"] = "totals",
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if sort not in (*defense_provider.METRICS, *KEYS["D/ST"], "name"):
        raise HTTPException(422, "Unknown defense metric")
    return service.summaries(
        session, season, season_type, history, q.strip(), sort, direction, basis, limit, offset
    )


@router.get("/{team}/games", response_model=GameHistory, response_model_exclude_unset=True)
def games(
    team: str,
    session: Database,
    season: Season,
    history: HistoryWindow,
    filters: Filters,
    season_type: Literal["REG", "POST"] = "REG",
):
    result = service.game_logs(
        session, defense_provider.team_code(team.upper()), season, season_type, history, filters
    )
    if result is None:
        raise HTTPException(404, "Team defense not imported")
    return result
