from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.research_schemas import TrendPage
from app.db import get_session
from app.trends.calculation import Policy
from app.trends.service import list_trends

router = APIRouter(prefix="/trends", tags=["Player trends"])
Label = Literal["rising", "falling", "steady", "insufficient_evidence"]


@router.get("", response_model=TrendPage, response_model_exclude_unset=True)
def trends(
    session: Annotated[Session, Depends(get_session)],
    sport: Literal["NBA", "NFL"],
    season: Annotated[int | None, Query(ge=2023, le=2100)] = None,
    season_type: Literal["REG", "POST"] = "REG",
    as_of: date | None = None,
    recent_games: Annotated[int | None, Query(ge=1, le=20)] = None,
    baseline_games: Annotated[int | None, Query(ge=1, le=40)] = None,
    min_recent: Annotated[int | None, Query(ge=1, le=20)] = None,
    min_baseline: Annotated[int | None, Query(ge=1, le=40)] = None,
    q: Annotated[str, Query(max_length=150)] = "",
    position: Annotated[str, Query(max_length=10)] = "",
    role_label: Label | None = None,
    production_label: Label | None = None,
    sort: Literal["name", "role_delta", "production_delta"] = "name",
    direction: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    settings = get_settings()
    current = settings.nba_season if sport == "NBA" else settings.nfl_season
    season = current if season is None else season
    cutoff = max(2023, current - 3) if sport == "NBA" else 2023
    if not cutoff <= season <= current:
        raise HTTPException(422, "Season is outside the supported history window")
    recent = recent_games if recent_games is not None else (5 if sport == "NBA" else 3)
    baseline = baseline_games if baseline_games is not None else (10 if sport == "NBA" else 3)
    try:
        policy = Policy(recent, baseline, min_recent or recent, min_baseline or baseline)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return list_trends(
        session,
        sport=sport,
        season=season,
        kind=season_type,
        as_of=as_of or datetime.now(UTC).date(),
        policy=policy,
        q=q.strip(),
        position=position,
        role_label=role_label,
        production_label=production_label,
        sort=sort,
        direction=direction,
        limit=limit,
        offset=offset,
    )
