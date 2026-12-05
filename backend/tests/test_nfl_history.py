import json
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest

from app.db import get_session
from app.identities.schemas import IdentityInput
from app.identities.service import resolve_identity
from app.nfl.models import NflAthlete, NflGame, NflLog
from app.nfl.provider import METRICS
from app.players.models import Sport


@pytest.fixture
def history(client):
    factory = contextmanager(client.app.dependency_overrides[get_session])
    data = json.loads((Path(__file__).parent / "fixtures/nfl_history.json").read_text())
    with factory() as session:
        for gsis, name in [("history-a", "Alpha"), ("history-b", "Beta")]:
            identity = resolve_identity(
                session,
                IdentityInput(
                    provider="nflverse:gsis",
                    sport=Sport.NFL,
                    provider_player_id=gsis,
                    source_name=name,
                    provenance="synthetic test fixture",
                ),
            )
            session.add(NflAthlete(gsis_id=gsis, identity_id=identity.id, name=name))
        session.flush()
        for row in data["games"]:
            game_id = f"history-{row['week']}"
            session.add(
                NflGame(
                    game_id=game_id,
                    season=2026,
                    season_type="REG",
                    week=row["week"],
                    gameday=date.fromisoformat(row["date"]),
                    home_team="KC",
                    away_team="BUF",
                )
            )
            session.flush()
            stats = {m: 0 for m in METRICS}
            stats.update(
                fantasy_points_ppr=row["ppr"],
                passing_yards=row["yards"],
                completions=row["completions"],
                attempts=row["attempts"],
                fg_made=row["fg_made"],
                fg_att=row["fg_att"],
            )
            session.add(
                NflLog(
                    gsis_id="history-a",
                    game_id=game_id,
                    season=2026,
                    season_type="REG",
                    week=row["week"],
                    team="KC",
                    opponent="BUF",
                    position="QB",
                    stats=stats,
                )
            )
        session.add(
            NflLog(
                gsis_id="history-b",
                game_id="history-6",
                season=2026,
                season_type="REG",
                week=6,
                team="BUF",
                opponent="KC",
                position="QB",
                stats={**{m: 0 for m in METRICS}, "fantasy_points_ppr": 35},
            )
        )
        session.commit()
    return factory


def summary(client, query=""):
    return client.get(f"/api/v1/nfl/players?q=Alpha&{query}").json()["items"][0]


def test_totals_averages_and_weighted_percentages(client, history):
    item = summary(client)
    assert item["logs"] == 5  # The missing week is neither a zero nor an inferred DNP.
    assert item["stats"]["fantasy_points_ppr"] == 130
    assert item["averages"]["fantasy_points_ppr"] == 26
    assert item["rates"]["completion_pct"]["value"] == 40  # 16 / 40, not mean(game %).
    assert item["rates"]["field_goal_pct"]["value"] == 10  # 1 / 10, not mean(game %).
    assert item["rates"]["catch_pct"]["value"] is None
    assert item["rates"]["catch_pct"]["denominator"] == 0
    assert item["period_start"] == "2026-09-03"
    assert item["period_end"] == "2026-10-08"


def test_missing_values_do_not_turn_into_zero_or_complete_totals(client, history):
    item = summary(client)
    assert item["stats"]["passing_yards"] is None
    assert item["averages"]["passing_yards"] is None
    assert item["coverage"]["passing_yards"] == {
        "observed": 4,
        "expected": 5,
        "missing": 1,
        "complete": False,
    }
    assert item["stats"]["targets"] == 0


def test_recent_window_and_detail_use_identical_records(client, history):
    item = summary(client, "window=last3")
    assert item["logs"] == 3
    assert item["stats"]["fantasy_points_ppr"] == 120
    assert item["averages"]["fantasy_points_ppr"] == 40
    assert not item["short_sample"]
    detail = client.get("/api/v1/nfl/players/history-a/games?window=last3").json()
    assert [row["week"] for row in detail["items"]] == [6, 5, 4]
    assert detail["summary"]["stats"] == item["stats"]
    assert detail["selection"]["requested_logs"] == 3
    assert detail["source"] == "nflverse"


def test_dates_are_inclusive_and_applied_before_last_n(client, history):
    query = "window=last5&date_from=2026-09-10&date_to=2026-10-01"
    item = summary(client, query)
    assert item["logs"] == 3
    assert item["short_sample"]
    assert item["stats"]["fantasy_points_ppr"] == 70
    assert item["averages"]["fantasy_points_ppr"] == pytest.approx(70 / 3)
    item = summary(client, query.replace("last5", "last3"))
    assert not item["short_sample"]
    item = summary(client, "date_from=2026-09-10&date_to=2026-09-10")
    assert item["logs"] == 1 and item["stats"]["fantasy_points_ppr"] == 0


def test_average_sorting_and_short_samples(client, history):
    totals = client.get("/api/v1/nfl/players?limit=1").json()
    averages = client.get("/api/v1/nfl/players?basis=averages&limit=1&window=last5").json()
    assert totals["items"][0]["name"] == "Alpha"
    assert averages["items"][0]["name"] == "Beta"
    assert averages["items"][0]["short_sample"]
    assert averages["items"][0]["averages"]["fantasy_points_ppr"] == 35
    assert averages["basis"] == "averages"
    assert (
        client.get("/api/v1/nfl/players?basis=averages&offset=1&limit=1").json()["items"][0]["name"]
        == "Alpha"
    )


def test_empty_scope_and_invalid_parameters(client, history):
    for query in ["date_to=2025-12-31", "season_type=POST", "season=2025"]:
        assert client.get(f"/api/v1/nfl/players?{query}").json()["items"] == []
        result = client.get(f"/api/v1/nfl/players/history-a/games?{query}").json()
        assert result["summary"]["logs"] == 0
        assert result["summary"]["stats"]["fantasy_points_ppr"] is None
        assert result["summary"]["rates"]["completion_pct"]["value"] is None
    for query in ["window=last0", "date_from=bad", "date_from=2026-10-08&date_to=2026-09-03"]:
        for endpoint in ["players", "players/history-a/games"]:
            assert client.get(f"/api/v1/nfl/{endpoint}?{query}").status_code == 422
    assert client.get("/api/v1/nfl/players?basis=unknown").status_code == 422


def test_correction_is_visible_without_rebuilding_summaries(client, history):
    with history() as session:
        log = session.get(NflLog, ("history-a", "history-1"))
        log.stats = {**log.stats, "fantasy_points_ppr": 12}
        session.commit()
    item = summary(client)
    assert item["stats"]["fantasy_points_ppr"] == 132
    assert item["averages"]["fantasy_points_ppr"] == 26.4


def test_game_log_pagination_filters_and_schedule_context(client, history):
    url = "/api/v1/nfl/players/history-a/games"
    first = client.get(url + "?limit=2").json()
    second = client.get(url + "?limit=2&offset=2").json()
    assert first["total"] == 5
    assert len(first["items"]) == len(second["items"]) == 2
    assert first["summary"] == second["summary"]
    assert not {row["game_id"] for row in first["items"]} & {
        row["game_id"] for row in second["items"]
    }
    assert client.get(url + "?opponent=buf&window=last3").json()["total"] == 3
    assert client.get(url + "?opponent=KC").json()["total"] == 0
    assert client.get(url + "?participation=dnp").json()["total"] == 0
    assert first["items"][0]["participation"] == "recorded"
    assert first["schedule"]["team"] == "KC"
    with history() as session:
        game = session.get(NflGame, "history-6")
        game.home_score = 0
        game.away_score = 3
        session.commit()
    result = client.get(url + "?game_status=result_available").json()
    assert result["total"] == 1
    assert result["items"][0]["home_score"] == 0
    assert client.get(url + "?game_status=final").json()["total"] == 0
    assert client.get(url + "?game_id=history-1&game_id=history-6").json()["total"] == 2
