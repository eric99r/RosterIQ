import csv
import io
from contextlib import contextmanager

import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.imports.models import ImportRun, RunStatus
from app.nba import service
from app.nba.models import NbaLog
from app.nba.provider import METRICS, normalize


def snapshot(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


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
