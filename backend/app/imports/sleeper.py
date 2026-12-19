"""Tracked application boundary; no provider calls run from HTTP requests."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.imports.models import ImportRun, RunStatus
from app.imports.service import fail_run, start_run
from app.providers.eligibility import Eligibility, prune_seed_players
from app.providers.roster_status import attach_roster, fetch_roster
from app.providers.sleeper import import_catalog, load_snapshot, parse_catalog, reconcile_roster


class TrackedImportError(Exception):
    """Only a static message and run ID may reach CLI logs."""


def run_import(
    factory,
    path: Path,
    *,
    offline: bool = False,
    eligibility: Eligibility | None = None,
    prune_obsolete: bool = False,
    existing_only: bool = False,
    roster_season: int | None = None,
) -> dict:
    if prune_obsolete and eligibility is None:
        raise ValueError("Cleanup requires activity evidence")
    run_id = start_run(
        factory,
        source="sleeper",
        dataset="players",
        scope="NFL",
        fetch_mode="file" if offline else "pending",
    )
    try:
        snapshot = load_snapshot(path, offline=offline)
        parse_catalog(snapshot.payload)
        with factory() as session:
            run = session.get(ImportRun, run_id)
            run.fetch_mode = snapshot.mode
            run.snapshot_at = snapshot.snapshot_at
            run.snapshot_sha256 = snapshot.sha256
            run.fetched_at = snapshot.fetched_at
            if run.fetched_at is None:
                # Recover verified fetch time by content, never by a possibly touched file mtime.
                run.fetched_at = session.scalar(
                    select(ImportRun.fetched_at)
                    .where(
                        ImportRun.source == "sleeper",
                        ImportRun.dataset == "players",
                        ImportRun.scope == "NFL",
                        ImportRun.snapshot_sha256 == snapshot.sha256,
                        ImportRun.status == RunStatus.SUCCEEDED,
                        ImportRun.fetched_at.is_not(None),
                    )
                    .order_by(ImportRun.fetched_at.desc())
                    .limit(1)
                )
            run.rows_seen = len(snapshot.payload) if isinstance(snapshot.payload, dict) else 0
            session.commit()  # Metadata survives a later rollback of catalog writes.
        roster = fetch_roster(roster_season) if roster_season else None
        roster_fetched = datetime.now(UTC)
        with factory() as session:
            result = (
                {"processed": 0, "skipped_defenses": 0}
                if existing_only
                else import_catalog(
                    session, snapshot.payload, commit=False, eligibility=eligibility
                )
            )
            if prune_obsolete:
                result["deleted_obsolete"] = prune_seed_players(
                    session, eligibility.obsolete_ids(snapshot.payload)
                )
            run = session.get(ImportRun, run_id)
            updated = reconcile_roster(session, snapshot.payload, run.fetched_at, datetime.now(UTC))
            if roster is not None:
                attach_roster(session, roster, snapshot.payload, roster_season, roster_fetched)
            if existing_only:
                result["processed"] = updated
            run.status = RunStatus.SUCCEEDED
            run.ended_at = datetime.now(UTC)
            run.rows_written = result["processed"]
            run.rows_skipped = result["skipped_defenses"] + result.get("skipped_obsolete", 0)
            session.commit()  # Data and success status become visible together.
        return {"run_id": str(run_id), **result}
    except (KeyboardInterrupt, SystemExit):
        fail_run(factory, run_id, interrupted=True)
        raise
    except Exception:
        fail_run(factory, run_id)
        raise TrackedImportError(f"Import failed; inspect run {run_id}") from None
