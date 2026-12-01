import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_session
from app.imports.models import ImportRun, RunStatus
from app.imports.service import serialize_run
from app.imports.sleeper import TrackedImportError, run_import
from app.players.models import Player
from app.providers.sleeper import CatalogSnapshot

PAYLOAD = {"123": {"player_id": "123", "full_name": "Example Player", "position": "QB"}}


@pytest.fixture
def factory(client):
    return contextmanager(client.app.dependency_overrides[get_session])


def test_file_import_history_and_replay(client, factory, tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(PAYLOAD))
    first = run_import(factory, path, offline=True)
    second = run_import(factory, path, offline=True)
    assert first["run_id"] != second["run_id"]
    assert client.get("/api/v1/players").json()["total"] == 1
    page = client.get("/api/v1/imports/runs?source=sleeper&scope=NFL&limit=1").json()
    assert page["total"] == 2
    assert len(page["items"]) == 1
    record = client.get(f"/api/v1/imports/runs/{first['run_id']}").json()
    assert record["status"] == "succeeded"
    assert record["fetch_mode"] == "file"
    assert record["rows_seen"] == record["rows_written"] == 1
    assert record["source_as_of"] is None and record["fetched_at"] is None
    assert record["snapshot_at"] is not None
    assert client.get("/api/v1/imports/freshness").json()["freshness"] == "unknown"
    assert client.get("/api/v1/imports/runs?scope=NBA").json()["total"] == 0
    assert client.get("/api/v1/imports/runs?offset=2").json()["items"] == []


def test_failed_import_preserves_catalog_and_records_sanitized_error(client, factory, tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(PAYLOAD))
    good = run_import(factory, path, offline=True)

    def bad_import(session, payload, **kwargs):
        session.add(Player(provider="bad", provider_player_id="1", name="Bad", sport="NFL"))
        session.flush()
        raise ValueError("SECRET https://user:password@private.example?token=SECRET")

    with patch("app.imports.sleeper.import_catalog", side_effect=bad_import):
        with pytest.raises(TrackedImportError) as error:
            run_import(factory, path, offline=True)
    assert "SECRET" not in str(error.value)
    page = client.get("/api/v1/imports/runs").json()
    failed = next(row for row in page["items"] if row["status"] == "failed")
    assert failed["rows_written"] == 0
    assert failed["rows_seen"] == 1
    assert "SECRET" not in json.dumps(page)
    assert client.get("/api/v1/players").json()["total"] == 1
    freshness = client.get("/api/v1/imports/freshness").json()
    assert freshness["last_successful_run"]["id"] == good["run_id"]
    assert freshness["latest_run"]["status"] == "failed"


def test_network_then_cache_preserves_fetch_time_and_exposes_staleness(client, factory, tmp_path):
    fetched = datetime.now(UTC) - timedelta(days=2)
    network = CatalogSnapshot(PAYLOAD, "network", fetched, fetched, "a" * 64)
    cached = CatalogSnapshot(PAYLOAD, "cache", None, datetime.now(UTC), "a" * 64)
    with patch("app.imports.sleeper.load_snapshot", side_effect=[network, cached]):
        run_import(factory, tmp_path / "cache")
        latest = run_import(factory, tmp_path / "cache")
    record = client.get(f"/api/v1/imports/runs/{latest['run_id']}").json()
    assert record["fetch_mode"] == "cache"
    assert datetime.fromisoformat(record["fetched_at"].replace("Z", "+00:00")) == fetched
    result = client.get("/api/v1/imports/freshness").json()
    assert result["freshness"] == "stale"
    assert result["age_seconds"] >= 172800


def test_fresh_network_snapshot_and_unknown_cache(client, factory, tmp_path):
    now = datetime.now(UTC)
    fresh = CatalogSnapshot(PAYLOAD, "network", now, now, "a" * 64)
    unknown = CatalogSnapshot(PAYLOAD, "cache", None, now, "b" * 64)
    with patch("app.imports.sleeper.load_snapshot", return_value=fresh):
        run_import(factory, tmp_path / "cache")
    assert client.get("/api/v1/imports/freshness").json()["freshness"] == "fresh"
    with patch("app.imports.sleeper.load_snapshot", return_value=unknown):
        run_import(factory, tmp_path / "cache")
    assert client.get("/api/v1/imports/freshness").json()["freshness"] == "unknown"


@pytest.mark.parametrize("failure", [OSError("secret filename"), ValueError("secret payload")])
def test_fetch_failure_still_has_run_record(client, factory, tmp_path, failure):
    with patch("app.imports.sleeper.load_snapshot", side_effect=failure):
        with pytest.raises(TrackedImportError):
            run_import(factory, tmp_path / "cache")
    row = client.get("/api/v1/imports/runs").json()["items"][0]
    assert row["status"] == "failed" and row["ended_at"] is not None
    assert "secret" not in json.dumps(row)
    assert client.get("/api/v1/imports/freshness").json()["last_successful_run"] is None


def test_interrupt_is_recorded(client, factory, tmp_path):
    with patch("app.imports.sleeper.load_snapshot", side_effect=KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            run_import(factory, tmp_path / "cache")
    assert client.get("/api/v1/imports/runs").json()["items"][0]["status"] == "interrupted"


def test_partial_does_not_replace_complete_success(client, factory, tmp_path):
    path = tmp_path / "catalog"
    path.write_text(json.dumps(PAYLOAD))
    good = run_import(factory, path, offline=True)
    with factory() as session:
        session.add(
            ImportRun(
                source="sleeper",
                dataset="players",
                scope="NFL",
                status=RunStatus.PARTIAL,
                started_at=datetime.now(UTC),
                ended_at=datetime.now(UTC),
                fetch_mode="network",
                rows_seen=10,
                rows_written=5,
                rows_skipped=5,
            )
        )
        session.commit()
    result = client.get("/api/v1/imports/freshness").json()
    assert result["latest_run"]["status"] == "partial"
    assert result["last_successful_run"]["id"] == good["run_id"]


def test_abandoned_run_is_reported_without_mutating_history(factory, client):
    with factory() as session:
        row = ImportRun(
            source="sleeper",
            dataset="players",
            scope="NFL",
            status=RunStatus.RUNNING,
            started_at=datetime.now(UTC) - timedelta(hours=2),
            fetch_mode="pending",
        )
        session.add(row)
        session.commit()
        run_id = row.id
    record = client.get(f"/api/v1/imports/runs/{run_id}").json()
    assert record["status"] == "running" and record["effective_status"] == "interrupted"
    with factory() as session:
        assert session.get(ImportRun, run_id).ended_at is None


def test_cli_errors_never_print_provider_details(factory, monkeypatch, capsys, tmp_path):
    from app.providers import import_players

    activity = tmp_path / "activity.csv"
    activity.write_text("gsis_id,last_season\nx,2026\n")
    monkeypatch.setattr(
        "sys.argv",
        [
            "import_players",
            "--file",
            str(tmp_path / "secret"),
            "--season",
            "2026",
            "--activity-file",
            str(activity),
        ],
    )
    monkeypatch.setattr(import_players, "build_session_factory", lambda engine: factory)
    assert import_players.main() == 1
    assert "secret" not in capsys.readouterr().err


def test_run_api_validation_and_empty_state(client):
    assert client.get("/api/v1/imports/freshness").json()["freshness"] == "unknown"
    assert client.get(f"/api/v1/imports/runs/{uuid4()}").status_code == 404
    for url in ("/runs?limit=101", "/runs?offset=-1", "/runs/not-uuid", "/freshness?scope="):
        assert client.get("/api/v1/imports" + url).status_code == 422


def test_success_marker_commits_with_data(factory, tmp_path):
    path = tmp_path / "catalog"
    path.write_text(json.dumps(PAYLOAD))
    result = run_import(factory, path, offline=True)
    with factory() as session:
        assert session.get(ImportRun, UUID(result["run_id"])).status == RunStatus.SUCCEEDED
        assert session.scalar(select(Player)).name == "Example Player"


def test_recent_running_status_is_not_interrupted():
    row = ImportRun(status=RunStatus.RUNNING, started_at=datetime.now(UTC))
    assert serialize_run(row)["effective_status"] == RunStatus.RUNNING


def test_live_loader_then_cached_import_does_not_refetch(client, factory, tmp_path):
    path = tmp_path / "catalog"
    with patch("app.providers.sleeper.urlopen") as request:
        request.return_value.__enter__.return_value.read.return_value = json.dumps(PAYLOAD).encode()
        first = run_import(factory, path)
        second = run_import(factory, path)
        request.assert_called_once()
    one = client.get(f"/api/v1/imports/runs/{first['run_id']}").json()
    two = client.get(f"/api/v1/imports/runs/{second['run_id']}").json()
    assert one["fetch_mode"] == "network" and two["fetch_mode"] == "cache"
    assert one["fetched_at"] == two["fetched_at"]
    assert one["snapshot_sha256"] == two["snapshot_sha256"]


def test_catalog_commit_failure_keeps_history_but_not_data(client, factory, tmp_path, monkeypatch):
    path = tmp_path / "catalog"
    path.write_text(json.dumps(PAYLOAD))
    original = Session.commit
    commits = 0

    def commit(session):
        nonlocal commits
        commits += 1
        if commits == 3:
            raise SQLAlchemyError("secret SQL connection details")
        return original(session)

    monkeypatch.setattr(Session, "commit", commit)
    with pytest.raises(TrackedImportError):
        run_import(factory, path, offline=True)
    assert client.get("/api/v1/players").json()["total"] == 0
    row = client.get("/api/v1/imports/runs").json()["items"][0]
    assert row["status"] == "failed"
    assert row["rows_seen"] == 1 and row["rows_written"] == 0
