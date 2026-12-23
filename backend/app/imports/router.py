from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.imports import service
from app.imports.models import ImportRun
from app.imports.public import is_public
from app.imports.schemas import FreshnessRead, RunPage, RunRead

router = APIRouter(prefix="/imports", tags=["imports"])
Database = Annotated[Session, Depends(get_session)]
Filter = Annotated[str | None, Query(min_length=1, max_length=100)]


@router.get("/runs", response_model=RunPage)
def runs(
    session: Database,
    source: Filter = None,
    dataset: Filter = None,
    scope: Filter = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_runs(
        session, source=source, dataset=dataset, scope=scope, limit=limit, offset=offset
    )


@router.get("/runs/{run_id}", response_model=RunRead)
def run(run_id: UUID, session: Database):
    record = session.get(ImportRun, run_id)
    if record is None or not is_public(record.source, record.dataset, record.scope):
        raise HTTPException(404, "Import run not found")
    return service.serialize_run(record)


@router.get("/freshness", response_model=FreshnessRead)
def freshness(
    session: Database,
    source: Annotated[str, Query(min_length=1, max_length=50)] = "sleeper",
    dataset: Annotated[str, Query(min_length=1, max_length=50)] = "players",
    scope: Annotated[str, Query(min_length=1, max_length=100)] = "NFL",
):
    if not is_public(source, dataset, scope):
        raise HTTPException(404, "Import scope not found")
    return service.freshness(session, source=source, dataset=dataset, scope=scope)
