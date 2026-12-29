import csv
import io
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.imports.models import ImportRun, RunStatus
from app.nba import service
from app.nba.models import NbaAthlete, NbaGame, NbaLog
from app.nba.positions import matches_position, parse_positions
from app.nba.provider import METRICS, normalize
from app.nba.schedule import normalize_schedule
from app.nba.scoring import fantasy_points


def snapshot(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


@pytest.fixture(autouse=True)
def schedule_source(monkeypatch):
    monkeypatch.setattr(service, "fetch_positions", lambda season: {})
    monkeypatch.setattr(
        service,
        "fetch_schedule",
        lambda season: snapshot(
            [
                {
                    "game_id": f"g{i}",
                    "season": str(season + 1),
                    "season_type": "2",
                    "game_date": f"{season}-10-{18 + i * 2}",
                    "home_abbreviation": "BOS",
                    "away_abbreviation": "NY",
                    "status_type_name": "STATUS_FINAL",
                    "status_type_completed": "true",
                }
                for i in range(1, 4)
            ]
        ),
    )


def observations():
    base = dict(
        game_id="g1",
        season="2027",
        season_type="2",
        game_date="2026-10-20",
        athlete_id="001",
        athlete_display_name="Sample Guard",
        team_abbreviation="BOS",
        opponent_team_abbreviation="NY",
        athlete_position_abbreviation="PG",
        did_not_play="false",
        starter="true",
        reason="COACH'S DECISION",
        **{m: "0" for m in METRICS},
    )
    return [
        dict(base, points="10", minutes="20", field_goals_made="1", field_goals_attempted="1"),
        dict(
            base,
            game_id="g2",
            game_date="2026-10-22",
            points="0",
            minutes="10",
            field_goals_attempted="9",
        ),
        dict(
            base,
            game_id="g3",
            game_date="2026-10-24",
            did_not_play="true",
            starter="false",
            **{m: "" for m in METRICS},
        ),
    ]


@pytest.fixture
def factory(client):
    return contextmanager(client.app.dependency_overrides[get_session])


def test_import_summaries_and_dnp(client, factory, monkeypatch):
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(observations()))
    service._refresh(factory, 2026)
    service._refresh(factory, 2026)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(NbaLog)) == 3
    result = client.get("/api/v1/nba/players").json()
    assert result["total"] == 1
    row = result["items"][0]
    assert row["espn_id"] == "001"
    assert row["logs"] == 2
    assert row["averages"]["points"] == 5
    assert row["rates"]["field_goal_pct"]["value"] == 10
    assert row["advanced_metrics"]["effective_fg_pct"]["value"] == 10
    assert row["advanced_metrics"]["start_rate"]["value"] == 100
    assert client.get("/api/v1/nba/players?sort=effective_fg_pct").status_code == 200
    assert row["rates"]["free_throw_pct"]["value"] is None
    logs = client.get("/api/v1/nba/players/001/games").json()
    assert len(logs["items"]) == 3
    assert logs["items"][0]["did_not_play"] is True
    assert logs["items"][1]["reason"] is None
    recent = client.get("/api/v1/nba/players/001/games?window=last3").json()
    assert len(recent["items"]) == 2
    assert recent["summary"]["short_sample"] is True
    zero = client.get("/api/v1/nba/players?date_from=2026-10-22&date_to=2026-10-22").json()[
        "items"
    ][0]
    assert zero["logs"] == 1 and zero["averages"]["points"] == 0
    assert client.get("/api/v1/nba/players?q=missing").json()["total"] == 0
    assert client.get("/api/v1/nba/players?q=%25").json()["total"] == 0
    assert client.get("/api/v1/nba/players?offset=1").json()["items"] == []
    assert client.get("/api/v1/nba/players?season_type=POST").json()["total"] == 0


def test_correction_and_rollback(client, factory, monkeypatch):
    rows = observations()
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(rows))
    service._refresh(factory, 2026)
    rows[0]["points"] = "12"
    service._refresh(factory, 2026)
    assert client.get("/api/v1/nba/players").json()["items"][0]["stats"]["points"] == 12
    rows.append(rows[0])
    with pytest.raises(service.RefreshFailed):
        service._refresh(factory, 2026)
    assert client.get("/api/v1/nba/players").json()["items"][0]["stats"]["points"] == 12
    state = client.get("/api/v1/nba/status").json()
    assert state["latest_run"]["status"] == "failed"
    assert state["last_successful_run"]["status"] == "succeeded"
    with factory() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(ImportRun)
                .where(ImportRun.status == RunStatus.FAILED)
            )
            == 1
        )


def test_missing_and_unknown_participation(client, factory, monkeypatch):
    rows = observations()
    rows[0]["rebounds"] = ""
    rows[1]["did_not_play"] = ""
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(rows))
    service._refresh(factory, 2026)
    result = client.get("/api/v1/nba/players").json()["items"][0]
    assert result["logs"] == 1
    assert result["stats"]["rebounds"] is None
    assert result["coverage"]["rebounds"]["missing"] == 1


def test_anonymous_rows_are_counted_and_never_assigned_to_players():
    rows = observations()
    rows.append(dict(rows[0], athlete_id="", athlete_display_name=""))
    athletes, logs, skipped = normalize(snapshot(rows), 2026)
    assert list(athletes) == ["001"]
    assert len(logs) == 3
    assert skipped == 1
    with pytest.raises(ValueError, match="Empty NBA snapshot"):
        normalize(snapshot([rows[-1]]), 2026)


@pytest.mark.parametrize(
    "changes",
    [
        {"season": "2026"},
        {"points": "NaN"},
        {"points": "-1"},
        {"field_goals_made": "2"},
        {"did_not_play": "true"},
        {"game_date": "2022-10-20"},
    ],
)
def test_reject_bad_source(changes):
    rows = observations()
    rows[0].update(changes)
    with pytest.raises(ValueError):
        normalize(snapshot(rows), 2026)


def test_history_boundary_and_validation(client, factory, monkeypatch):
    assert client.get("/api/v1/nba/status").json()["supported_seasons"] == [2026, 2025, 2024, 2023]
    for suffix in (
        "season=2022",
        "season=2027",
        "window=last9",
        "sort=unknown",
        "limit=0",
        "date_from=2026-12-02&date_to=2026-12-01",
    ):
        assert client.get(f"/api/v1/nba/players?{suffix}").status_code == 422
    assert client.post("/api/v1/nba/refresh").status_code == 400
    assert client.get("/api/v1/nba/players/missing/games").status_code == 404
    with pytest.raises(ValueError):
        service.refresh(factory, 2022)
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(observations()))
    service._refresh(factory, 2026)
    with pytest.raises(service.RefreshCooldown):
        service.refresh(factory, 2026)


def test_paginated_logs_status_opponent_and_exact_evidence(client, factory, monkeypatch):
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(observations()))
    service._refresh(factory, 2026)
    url = "/api/v1/nba/players/001/games"
    first = client.get(url + "?limit=1").json()
    second = client.get(url + "?limit=1&offset=1").json()
    assert first["total"] == 3 and len(first["items"]) == 1
    assert first["items"][0]["game_id"] != second["items"][0]["game_id"]
    assert first["summary"] == second["summary"]
    assert first["summary"]["logs"] == 2
    assert first["source_status"]["last_successful_run"]["snapshot_sha256"]
    assert client.get(url + "?opponent=ny&game_status=final").json()["total"] == 3
    dnp = client.get(url + "?participation=dnp").json()
    assert dnp["total"] == 1 and dnp["summary"]["logs"] == 0
    assert client.get(url + "?game_id=g1&game_id=g2").json()["total"] == 2
    assert (
        client.get(url + "?date_from=2026-10-22&date_to=2026-10-22").json()["items"][0]["stats"][
            "points"
        ]
        == 0
    )
    assert client.get(url + "?opponent=LA").json()["total"] == 0
    assert client.get(url + "?offset=100").json()["items"] == []
    with factory() as session:
        session.get(NbaGame, "g1").status = "postponed"
        session.delete(session.get(NbaGame, "g2"))
        session.commit()
    assert client.get(url + "?game_status=postponed").json()["total"] == 1
    assert client.get(url + "?game_status=unknown").json()["items"][0]["game_id"] == "g2"
    for query in (
        "limit=101",
        "offset=-1",
        "game_status=bad",
        "participation=bye",
        "game_id=" + "x" * 101,
    ):
        assert client.get(url + "?" + query).status_code == 422


def test_schedule_validation_failure_retains_logs_and_schedule(client, factory, monkeypatch):
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(observations()))
    service._refresh(factory, 2026)
    monkeypatch.setattr(service, "fetch_schedule", lambda season: b"bad,schema\n1,2")
    with pytest.raises(service.RefreshFailed):
        service._refresh(factory, 2026)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(NbaGame)) == 3
        assert session.scalar(select(func.count()).select_from(NbaLog)) == 3
    assert client.get("/api/v1/nba/status").json()["latest_run"]["status"] == "failed"


def test_incomplete_snapshot_retains_previous_success(client, factory, monkeypatch):
    rows = observations()
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(rows))
    first = service._refresh(factory, 2026)
    schedule = list(csv.DictReader(io.StringIO(service.fetch_schedule(2026).decode())))
    monkeypatch.setattr(service, "fetch_schedule", lambda season: snapshot(schedule))
    rows.pop(0)
    with pytest.raises(service.RefreshFailed):
        service._refresh(factory, 2026)
    rows.insert(0, observations()[0])
    schedule.pop()
    with pytest.raises(service.RefreshFailed):
        service._refresh(factory, 2026)
    state = client.get("/api/v1/nba/status").json()
    assert state["last_successful_run"]["id"] == first["run_id"]
    assert state["latest_run"]["status"] == "failed"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(NbaGame)) == 3
        assert session.scalar(select(func.count()).select_from(NbaLog)) == 3


def test_schedule_and_player_corrections_preserve_identity(client, factory, monkeypatch):
    rows = observations()
    schedule = list(csv.DictReader(io.StringIO(service.fetch_schedule(2026).decode())))
    for game in schedule:
        game.update(time_valid="false", start_date="")
    schedule[0].update(time_valid="true", start_date="2026-10-21T00:30Z")
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(rows))
    monkeypatch.setattr(service, "fetch_schedule", lambda season: snapshot(schedule))
    service._refresh(factory, 2026)
    with factory() as session:
        identity = session.get(NbaAthlete, "001").identity_id
    rows.pop(0)
    schedule[0].update(status_type_name="STATUS_CANCELED", status_type_completed="true")
    rows[0]["points"] = "8"
    for row in rows:
        row["athlete_display_name"] = "Corrected Guard"
    service._refresh(factory, 2026)
    service._refresh(factory, 2026)
    with factory() as session:
        assert session.get(NbaAthlete, "001").identity_id == identity
        assert session.get(NbaGame, "g1").status == "cancelled"
        assert session.get(NbaGame, "g1").starts_at.replace(tzinfo=UTC) == datetime(
            2026, 10, 21, 0, 30, tzinfo=UTC
        )
        assert session.get(NbaGame, "g2").starts_at is None
        assert session.scalar(select(func.count()).select_from(NbaGame)) == 3
        assert session.scalar(select(func.count()).select_from(NbaLog)) == 2
    result = client.get("/api/v1/nba/players/001/games").json()
    assert result["name"] == "Corrected Guard"
    assert result["summary"]["stats"]["points"] == 8


def test_schedule_statuses_and_conflicting_completion():
    row = {
        "game_id": "g1",
        "season": "2027",
        "season_type": "2",
        "game_date": "2026-10-20",
        "home_abbreviation": "BOS",
        "away_abbreviation": "NY",
        "status_type_name": "STATUS_CANCELED",
        "status_type_completed": "true",
    }
    assert normalize_schedule(snapshot([row]), 2026)[0]["status"] == "cancelled"
    for flag, tipoff in (
        ("false", "2026-10-21T00:30Z"),
        ("true", "2026-10-20T20:30"),
        ("true", "2026-10-21T20:30Z"),
        ("true", "invalid"),
    ):
        untimed = dict(row, time_valid=flag, start_date=tipoff)
        assert normalize_schedule(snapshot([untimed]), 2026)[0]["starts_at"] is None
    placeholder = dict(
        row,
        home_abbreviation="TBD",
        away_abbreviation="TBD",
        status_type_name="STATUS_SCHEDULED",
        status_type_completed="false",
    )
    assert normalize_schedule(snapshot([placeholder]), 2026)[0]["home_team"] == "TBD"
    with pytest.raises(ValueError):
        normalize_schedule(
            snapshot(
                [dict(placeholder, status_type_name="STATUS_FINAL", status_type_completed="true")]
            ),
            2026,
        )
    for name, expected in [
        ("STATUS_POSTPONED", "postponed"),
        ("STATUS_SCHEDULED", "scheduled"),
        ("STATUS_IN_PROGRESS", "in_progress"),
        ("OTHER", "unknown"),
    ]:
        assert (
            normalize_schedule(snapshot([dict(row, status_type_name=name)]), 2026)[0]["status"]
            == expected
        )
    with pytest.raises(ValueError):
        normalize_schedule(
            snapshot([dict(row, status_type_name="STATUS_FINAL", status_type_completed="false")]),
            2026,
        )
    with pytest.raises(ValueError):
        normalize_schedule(snapshot([row, row]), 2026)
    with pytest.raises(ValueError):
        normalize_schedule(snapshot([dict(row, season="2026")]), 2026)


def test_positions_and_fantasy_ranking(client, factory, monkeypatch):
    rows = observations()
    rows.append(
        dict(
            rows[0],
            athlete_id="002",
            athlete_display_name="Other Player",
            points="1",
            assists="4",
            athlete_position_abbreviation="F",
        )
    )
    monkeypatch.setattr(service, "fetch", lambda season: snapshot(rows))
    monkeypatch.setattr(service, "fetch_positions", lambda season: {"001": "SG/PG"})
    service._refresh(factory, 2026)
    # Optional feed failure must preserve previous eligibility.
    monkeypatch.setattr(service, "fetch_positions", lambda season: {})
    service._refresh(factory, 2026)
    base = "/api/v1/nba/players"
    first = client.get(base).json()["items"][0]
    assert first["espn_id"] == "002" and first["averages"]["fantasy_points"] == 7
    assert client.get(base + "?position=SF").json()["total"] == 0
    for pos in ["PG", "SG", "G"]:
        row = client.get(base + "?position=" + pos).json()["items"][0]
        assert row["position"] == "SG/PG" and row["box_position"] == "PG"
        assert row["stats"]["fantasy_points"] == 10 and row["averages"]["fantasy_points"] == 5
    assert client.get(base + "?basis=totals").json()["items"][0]["espn_id"] == "001"
    url = "/api/v1/discovery/players?sport=NBA&sort=performance&direction=desc&limit=1"
    assert client.get(url).json()["items"][0]["name"] == "Other Player"
    assert client.get(url + "&stat_basis=stats").json()["items"][0]["name"] == "Sample Guard"
    assert client.get(url + "&position=PG").json()["total"] == 1
    assert client.get(url + "&ranked_only=true&q=sample").json()["items"][0]["rank"] == 2
    assert client.get(url + "&offset=1").json()["items"][0]["rank"] == 2
    logs = client.get(base + "/001/games").json()["items"]
    assert [g["stats"]["fantasy_points"] for g in logs] == [None, 0, 10]


def test_fantasy_inputs_and_specific_slots():
    assert (
        fantasy_points(dict(points=12, assists=4, rebounds=5, steals=1, blocks=2, turnovers=1))
        == 32
    )
    assert fantasy_points({"points": 12}) is None
    assert parse_positions(b'[{"id":123,"defaultPositionId":4,"eligibleSlots":[2,3,4,5,6,7]}]') == {
        "123": "PF/SF/C"
    }
    assert matches_position("PF/SF/C", "C")
    assert not matches_position("G", "PG")
    with pytest.raises(ValueError):
        parse_positions(b'[{"id":4},{"id":4}]')
