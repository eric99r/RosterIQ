from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.core.dependencies import Database
from app.core.research_schemas import DiscoveryPage
from app.players.discovery import discover
from app.players.models import Sport

router = APIRouter(prefix="/discovery", tags=["player discovery"])


@router.get("/players", response_model=DiscoveryPage, response_model_exclude_unset=True)
def players(
    session: Database,
    sport: Sport | None = None,
    q: Annotated[str, Query(max_length=150)] = "",
    team: Annotated[str, Query(max_length=50)] = "",
    position: Annotated[str, Query(max_length=30)] = "",
    resolution: Literal["all", "resolved", "unresolved"] = "all",
    sort: Literal["name", "last_observed", "performance"] = "name",
    direction: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    roster_status: Annotated[str, Query(max_length=30)] = "",
    asset_type: Literal["ATHLETE", "TEAM_DEFENSE"] = "ATHLETE",
    current_only: bool = False,
    include_stats: bool = False,
    ranked_only: bool = False,
    stat_basis: Literal["averages", "stats"] = "averages",
):
    return discover(
        session,
        sport,
        q.strip(),
        team.strip(),
        position.strip(),
        resolution,
        sort,
        direction,
        limit,
        offset,
        asset_type,
        roster_status,
        current_only,
        include_stats,
        stat_basis,
        ranked_only=ranked_only,
    )
