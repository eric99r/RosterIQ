from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.imports.models import ImportRun, RunStatus

STALE_AFTER_SECONDS = 86400
INTERRUPTED_AFTER_SECONDS = 3600


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def serialize_run(run: ImportRun, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    effective = run.status
    if run.status == RunStatus.RUNNING and utc(run.started_at) < now - timedelta(
        seconds=INTERRUPTED_AFTER_SECONDS
    ):
        effective = RunStatus.INTERRUPTED
    result = {column.name: getattr(run, column.name) for column in ImportRun.__table__.columns}
    for key in ("started_at", "ended_at", "source_as_of", "fetched_at", "snapshot_at"):
        if result[key] is not None:
            result[key] = utc(result[key])
    return {**result, "effective_status": effective}


def start_run(factory, *, source: str, dataset: str, scope: str, fetch_mode: str) -> UUID:
    with factory() as session:
        run = ImportRun(
            source=source,
            dataset=dataset,
            scope=scope,
            fetch_mode=fetch_mode,
            status=RunStatus.RUNNING,
            started_at=datetime.now(UTC),
        )
        session.add(run)
        session.commit()
        return run.id


def fail_run(factory, run_id: UUID, *, interrupted: bool = False) -> None:
    # Never persist exception text: it may include URLs, credentials, SQL, or file paths.
    with factory() as session:
        run = session.get(ImportRun, run_id)
        if run is not None and run.status == RunStatus.RUNNING:
            run.status = RunStatus.INTERRUPTED if interrupted else RunStatus.FAILED
            run.ended_at = datetime.now(UTC)
            run.error_summary = (
                "Import interrupted" if interrupted else "Import failed; data retained"
            )
            session.commit()


def list_runs(session: Session, *, source=None, dataset=None, scope=None, limit=20, offset=0):
    filters = [
        column == value
        for column, value in (
            (ImportRun.source, source),
            (ImportRun.dataset, dataset),
            (ImportRun.scope, scope),
        )
        if value is not None
    ]
    rows = session.scalars(
        select(ImportRun)
        .where(*filters)
        .order_by(ImportRun.started_at.desc(), ImportRun.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [serialize_run(run) for run in rows],
        "total": session.scalar(select(func.count()).select_from(ImportRun).where(*filters)),
        "limit": limit,
        "offset": offset,
    }


def freshness(session: Session, *, source: str, dataset: str, scope: str) -> dict:
    query = select(ImportRun).where(
        ImportRun.source == source, ImportRun.dataset == dataset, ImportRun.scope == scope
    )
    latest = session.scalar(
        query.order_by(ImportRun.started_at.desc(), ImportRun.id.desc()).limit(1)
    )
    success = session.scalar(
        query.where(ImportRun.status == RunStatus.SUCCEEDED)
        .order_by(ImportRun.ended_at.desc(), ImportRun.id.desc())
        .limit(1)
    )
    now = datetime.now(UTC)
    # A fresh import of an old file does not imply fresh provider data. Local-file mtimes
    # are diagnostic only; they are not evidence of when the source was fetched.
    timestamp = (success.source_as_of or success.fetched_at) if success else None
    age = (now - utc(timestamp)).total_seconds() if timestamp else None
    state = (
        "unknown" if age is None or age < 0 else ("stale" if age > STALE_AFTER_SECONDS else "fresh")
    )
    return {
        "source": source,
        "dataset": dataset,
        "scope": scope,
        "latest_run": serialize_run(latest, now=now) if latest else None,
        "last_successful_run": serialize_run(success, now=now) if success else None,
        "freshness": state,
        "age_seconds": age,
        "stale_after_seconds": STALE_AFTER_SECONDS,
    }
