from datetime import date
from typing import Annotated

from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.aggregation import Window, WindowName
from app.core.config import get_settings
from app.db import get_session

Database = Annotated[Session, Depends(get_session)]


def selected_window(
    window: WindowName = "season", date_from: date | None = None, date_to: date | None = None
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Start date must not be after end date")
    return Window(window, date_from, date_to)


HistoryWindow = Annotated[Window, Depends(selected_window)]


def selected_nfl_season(season: Annotated[int | None, Query(ge=2023, le=2100)] = None):
    value = season if season is not None else get_settings().nfl_season
    if value > get_settings().nfl_season:
        raise HTTPException(422, "Season is not yet supported")
    return value


NflSeason = Annotated[int, Depends(selected_nfl_season)]
