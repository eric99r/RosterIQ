import csv
import io
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.imports.models import ImportRun, RunStatus
from app.nfl import service
from app.nfl.models import NflAthlete, NflLog, NflTeamOpportunity
from app.nfl.provider import METRICS, normalize
from app.providers.sleeper import import_catalog


def encode(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def sources(yards="240", duplicate=False, season=2026):
    game = dict(
        game_id=f"{season}_01_KC_BAL",
        season=str(season),
        game_type="REG",
        week="1",
        gameday=f"{season}-09-10",
        home_team="BAL",
        away_team="KC",
        home_score="24",
        away_score="21",
    )
    row = dict(
        player_id="00-test",
        player_display_name="Test QB",
        position="QB",
        season=str(season),
        season_type="REG",
        week="1",
        game_id=game["game_id"],
        team="KC",
        opponent_team="BAL",
        **{m: "0" for m in METRICS},
    )
    row.update(passing_yards=yards, passing_tds="2", fantasy_points_ppr="20.4", targets="")
    return encode([row, row] if duplicate else [row]), encode([game])


def team_sources(season=2026):
    return encode(
        [
            dict(
                season=str(season),
                season_type="REG",
                week="1",
                game_id=f"{season}_01_KC_BAL",
                team=team,
                opponent_team=opponent,
                attempts="40",
                carries="30",
                targets="35",
            )
            for team, opponent in [("KC", "BAL"), ("BAL", "KC")]
        ]
    )


@pytest.fixture
def factory(client):
    return contextmanager(client.app.dependency_overrides[get_session])


@pytest.fixture
def providers():
    with (
        patch("app.nfl.service.fetch_sources", return_value=sources()) as fetch,
        patch("app.nfl.service.fetch_team_stats", side_effect=team_sources),
        patch("app.nfl.service.load_espn_crosswalk", return_value={}),
        patch(
            "app.nfl.service.load_catalog",
            return_value={
                "123": {
                    "gsis_id": "00-test",
                    "player_id": "123",
                    "full_name": "Different Name",
                    "position": "QB",
                }
            },
        ),
    ):
        yield fetch


def test_import_links_exact_ids_and_exposes_logs(client, factory, providers):
    with factory() as session:
        import_catalog(
            session, {"123": {"player_id": "123", "full_name": "Different Name", "position": "QB"}}
        )
    result = service._refresh(factory, 2026)
    assert result["game_logs"] == 1
    assert result["team_game_logs"] == 2
    player = client.get("/api/v1/players").json()["items"][0]
    assert client.get(f"/api/v1/nfl/catalog/{player['id']}").json()["gsis_id"] == "00-test"
    summary = client.get("/api/v1/nfl/players?season=2026&q=test&position=QB").json()
    assert summary["total"] == 1
    assert summary["items"][0]["stats"]["passing_yards"] == 240
    assert summary["items"][0]["stats"]["targets"] is None
    logs = client.get("/api/v1/nfl/players/00-test/games?season=2026").json()
    assert logs["identity_status"] == "linked"
    assert logs["items"][0]["gameday"] == "2026-09-10"
    assert logs["items"][0]["team_opportunity"]["attempts"] == 40
    assert logs["items"][0]["team_opportunity"]["import_run_id"] == result["run_id"]
    assert logs["summary"]["opportunity_shares"]["target_share"]["missing_player_logs"] == 1
    assert not logs["items"][0]["home"]
    status = client.get("/api/v1/nfl/status?season=2026").json()
    assert status["freshness"] == "fresh"
    assert status["last_successful_run"]["fetched_at"]
    assert status["last_successful_run"]["snapshot_sha256"]
    assert status["team_opportunity_coverage"]["known_counts"] == {
        "attempts": 2,
        "carries": 2,
        "targets": 2,
    }


def test_team_opportunity_replay_correction_and_missing_coverage(client, factory, providers):
    raw, schedule = sources()
    player_rows = list(csv.DictReader(io.StringIO(raw.decode())))
    schedule_rows = list(csv.DictReader(io.StringIO(schedule.decode())))
    team_rows = list(csv.DictReader(io.StringIO(team_sources().decode())))
    new_game = "2026_02_BAL_KC"
    player_rows[0]["attempts"] = "20"
    player_rows.append(
        dict(
            player_rows[0], game_id=new_game, week="2", team="BAL", opponent_team="KC", attempts="2"
        )
    )
    schedule_rows.append(dict(schedule_rows[0], game_id=new_game, week="2", gameday="2026-09-17"))
    for week in range(3, 19):
        if week != 8:
            schedule_rows.append(
                dict(
                    schedule_rows[0],
                    game_id=f"2026_{week:02}_KC_BAL",
                    week=str(week),
                    gameday=(datetime(2026, 9, 10) + timedelta(weeks=week - 1)).date().isoformat(),
                    home_score="",
                    away_score="",
                )
            )
    team_rows.extend(dict(row, game_id=new_game, week="2", attempts="20") for row in team_rows[:2])
    providers.return_value = encode(player_rows), encode(schedule_rows)
    with patch("app.nfl.service.fetch_team_stats", return_value=encode(team_rows[:2])):
        service._refresh(factory, 2026)
        share = client.get("/api/v1/nfl/players/00-test/games").json()["summary"][
            "opportunity_shares"
        ]["pass_attempt_share"]
        assert share["missing_team_logs"] == 1 and share["value"] is None
    with patch("app.nfl.service.fetch_team_stats", side_effect=lambda season: encode(team_rows)):
        first = service._refresh(factory, 2026)
        second = service._refresh(factory, 2026)
        assert first["team_game_logs"] == second["team_game_logs"] == 4
        with factory() as session:
            assert session.scalar(select(func.count()).select_from(NflTeamOpportunity)) == 4
        url = "/api/v1/nfl/players/00-test/games"
        result = client.get(url + "?limit=1").json()
        assert result["schedule"]["regular_season_bye"] == 8 and result["total"] == 2
        share = result["summary"]["opportunity_shares"]["pass_attempt_share"]
        assert share["value"] == pytest.approx(100 * 22 / 60)
        assert share["numerator"] == 22 and share["denominator"] == 60
        assert result["items"][0]["team_opportunity"]["team"] == "BAL"
        assert result["items"][0]["team_opportunity"]["import_run_id"] == second["run_id"]
        ranked = client.get("/api/v1/nfl/players?sort=pass_attempt_share").json()
        assert ranked["items"][0]["opportunity_shares"]["pass_attempt_share"] == share
        efficiency = client.get("/api/v1/nfl/players?sort=passing_yards_per_attempt").json()
        assert efficiency["items"][0]["advanced_metrics"]["passing_yards_per_attempt"][
            "value"
        ] == pytest.approx(480 / 22)
        trend = client.get(
            "/api/v1/trends?sport=NFL&recent_games=1&baseline_games=1&min_recent=1&min_baseline=1"
        ).json()["items"][0]
        assert (
            trend["opportunity_share"]["metrics"]["pass_attempt_share"]["percentage_point_delta"]
            == -40
        )
        team_rows[3]["attempts"] = ""
        service._refresh(factory, 2026)
        missing = client.get(url).json()["summary"]["opportunity_shares"]["pass_attempt_share"]
        assert missing["missing_team_logs"] == 1 and missing["value"] is None
        team_rows[3]["attempts"] = "1"
        service._refresh(factory, 2026)
        invalid = client.get(url).json()["summary"]["opportunity_shares"]["pass_attempt_share"]
        assert invalid["invalid_logs"] == 1 and invalid["value"] is None
        team_rows[3]["attempts"] = "10"
        corrected = service._refresh(factory, 2026)
        corrected_share = client.get(url).json()["summary"]["opportunity_shares"][
            "pass_attempt_share"
        ]
        assert corrected_share["value"] == 44
        team_rows.pop()
        with pytest.raises(service.RefreshFailed):
            service._refresh(factory, 2026)
        assert (
            client.get(url).json()["summary"]["opportunity_shares"]["pass_attempt_share"]
            == corrected_share
        )
        assert (
            client.get("/api/v1/nfl/status").json()["team_opportunity_coverage"]["import_run_id"]
            == corrected["run_id"]
        )


def test_zero_team_denominator_and_team_schema_validation(client, factory, providers):
    rows = list(csv.DictReader(io.StringIO(team_sources().decode())))
    rows[0]["attempts"] = "0"
    with patch("app.nfl.service.fetch_team_stats", side_effect=lambda season: encode(rows)):
        successful = service._refresh(factory, 2026)
        share = client.get("/api/v1/nfl/players/00-test/games").json()["summary"][
            "opportunity_shares"
        ]["pass_attempt_share"]
        assert share["complete"] and share["denominator"] == 0 and share["value"] is None
        assert share["zero_team_logs"] == 1
        for invalid in ("-1", "1.5", "NaN"):
            rows[0]["attempts"] = invalid
            with pytest.raises(service.RefreshFailed):
                service._refresh(factory, 2026)
        rows[0]["attempts"] = "0"
        rows.append(rows[0])
        with pytest.raises(service.RefreshFailed):
            service._refresh(factory, 2026)
        assert (
            client.get("/api/v1/nfl/status").json()["team_opportunity_coverage"]["import_run_id"]
            == successful["run_id"]
        )


def test_repeat_import_applies_corrections_without_duplicates(client, factory, providers):
    service._refresh(factory, 2026)
    providers.return_value = sources("300")
    service._refresh(factory, 2026)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(NflLog)) == 1
    row = client.get("/api/v1/nfl/players").json()["items"][0]
    assert row["stats"]["passing_yards"] == 300
    assert client.get("/api/v1/nfl/players/00-test/games").json()["identity_status"] == "unresolved"


def test_individual_defenders_are_excluded_from_fantasy_search(client, factory, providers):
    raw, schedule = sources()
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
    rows.append(
        dict(rows[0], player_id="00-def", player_display_name="Test Defender", position="LB")
    )
    providers.return_value = encode(rows), schedule
    with factory() as session:
        import_catalog(
            session,
            {
                "123": {"player_id": "123", "full_name": "Test QB", "position": "QB"},
                "456": {"player_id": "456", "full_name": "Test Defender", "position": "LB"},
            },
        )
    assert service._refresh(factory, 2026)["game_logs"] == 2
    endpoints = (
        "/api/v1/players?sport=NFL",
        "/api/v1/players?fantasy_only=true",
        "/api/v1/discovery/players?sport=NFL",
        "/api/v1/discovery/players?sport=NFL&current_only=true",
        "/api/v1/nfl/players?season=2026",
        "/api/v1/trends?sport=NFL&season=2026",
    )
    for endpoint in endpoints:
        assert client.get(endpoint).json()["total"] == 1
        assert client.get(endpoint + "&q=Defender").json()["total"] == 0
    assert client.get("/api/v1/nfl/players/00-def/games?season=2026").status_code == 404
    assert client.get("/api/v1/nfl/players/00-def/games?season=2025").status_code == 404
    assert client.get("/api/v1/discovery/players?sport=NFL&position=LB").json()["total"] == 0
    with factory() as session:
        identity = session.get(NflAthlete, "00-def").identity_id
    result = client.get(f"/api/v1/comparison?sport=NFL&selection=identity:{identity}")
    assert result.status_code == 404


def test_bad_refresh_keeps_previous_data_and_last_success(client, factory, providers):
    first = service._refresh(factory, 2026)
    providers.return_value = sources(duplicate=True)
    with pytest.raises(service.RefreshFailed):
        service._refresh(factory, 2026)
    status = client.get("/api/v1/nfl/status").json()
    assert status["last_successful_run"]["id"] == first["run_id"]
    assert status["latest_run"]["status"] == "failed"
    assert client.get("/api/v1/nfl/players").json()["items"][0]["stats"]["passing_yards"] == 240


def test_transaction_failure_rolls_back_deleted_logs(client, factory, providers):
    service._refresh(factory, 2026)
    from sqlalchemy.orm import Session

    original = Session.execute

    def fail_insert(self, statement, *args, **kwargs):
        if getattr(statement, "is_insert", False) and statement.table.name == "nfl_logs":
            raise ValueError("secret upstream information")
        return original(self, statement, *args, **kwargs)

    with patch.object(Session, "execute", fail_insert), pytest.raises(service.RefreshFailed):
        service._refresh(factory, 2026)
    assert client.get("/api/v1/nfl/players").json()["total"] == 1
    assert "secret" not in client.get("/api/v1/nfl/status").text


def test_seasons_filters_pagination_and_missing_rows(client, factory, providers):
    service._refresh(factory, 2026)
    providers.return_value = sources("100", season=2025)
    service._refresh(factory, 2025)
    assert (
        client.get("/api/v1/nfl/players?season=2025").json()["items"][0]["stats"]["passing_yards"]
        == 100
    )
    for query in ("offset=1", "q=%25", "position=WR", "season_type=POST"):
        assert client.get(f"/api/v1/nfl/players?{query}").json()["items"] == []
    assert client.get("/api/v1/nfl/players/00-test/games?season_type=POST").json()["items"] == []
    assert client.get("/api/v1/nfl/players/missing/games").status_code == 404
    for query in ("sort=bad", "season=2022", "season=2100", "limit=0", "offset=-1"):
        assert client.get(f"/api/v1/nfl/players?{query}").status_code == 422


def test_refresh_header_cooldown_and_busy(client, factory, providers):
    assert client.post("/api/v1/nfl/refresh").status_code == 400
    service._refresh(factory, 2026)
    with pytest.raises(service.RefreshCooldown):
        service.refresh(factory, 2026)
    assert service._refresh_lock.acquire(blocking=False)
    try:
        with pytest.raises(service.RefreshBusy):
            service.refresh(factory, 2026)
    finally:
        service._refresh_lock.release()
    for error, code in [
        (service.RefreshBusy, 409),
        (service.RefreshCooldown, 429),
        (service.RefreshFailed, 503),
    ]:
        with patch("app.nfl.service.refresh", side_effect=error):
            assert (
                client.post("/api/v1/nfl/refresh", headers={"X-RosterIQ-Refresh": "1"}).status_code
                == code
            )


@pytest.mark.parametrize("value", ["NaN", "Infinity", "not-a-number"])
def test_reject_nonfinite_and_invalid_stats(value):
    with pytest.raises(ValueError):
        normalize(*sources(value), 2026)


def test_old_refresh_is_stale_and_not_replaced_by_failure(client, factory, providers):
    service._refresh(factory, 2026)
    with factory() as session:
        run = session.scalar(select(ImportRun).where(ImportRun.status == RunStatus.SUCCEEDED))
        run.fetched_at = datetime.now(UTC) - timedelta(days=2)
        session.commit()
    assert client.get("/api/v1/nfl/status").json()["freshness"] == "stale"


def test_anonymous_rows_are_excluded_and_counted(client, factory, providers):
    raw, games = sources()
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
    rows.append({**rows[0], "player_id": "", "player_display_name": ""})
    providers.return_value = encode(rows), games
    result = service._refresh(factory, 2026)
    assert result["excluded_rows"] == 1
    status = client.get("/api/v1/nfl/status").json()
    assert status["latest_game_day"] == "2026-09-10"
    assert status["last_successful_run"]["rows_seen"] == 2
    assert status["last_successful_run"]["rows_written"] == 1
    assert status["last_successful_run"]["rows_skipped"] == 1


@pytest.mark.parametrize("gsis,expected", [(None, "linked"), ("different", "unresolved")])
def test_espn_crosswalk_without_name_matching(client, factory, providers, gsis, expected):
    catalog = {
        "123": {
            "player_id": "123",
            "gsis_id": gsis,
            "espn_id": 42,
            "full_name": "Different Name",
            "position": "QB",
        }
    }
    with factory() as session:
        import_catalog(session, catalog)
    with (
        patch("app.nfl.service.load_catalog", return_value=catalog),
        patch("app.nfl.service.load_espn_crosswalk", return_value={"42": "00-test"}),
    ):
        service._refresh(factory, 2026)
    assert client.get("/api/v1/nfl/players/00-test/games").json()["identity_status"] == expected


def test_cached_crosswalk_excludes_ambiguous_ids(tmp_path):
    from app.nfl.provider import load_espn_crosswalk

    path = tmp_path / "players.csv"
    path.write_text("gsis_id,espn_id\n00-a,42\n00-b,42\n00-c,43\n")
    with patch("app.nfl.provider.download") as download:
        assert load_espn_crosswalk(path) == {"43": "00-c"}
        download.assert_not_called()


def test_refresh_preserves_established_identity_when_crosswalk_expands(client, factory, providers):
    with factory() as session:
        import_catalog(
            session,
            {
                "123": {"player_id": "123", "full_name": "Original", "position": "QB"},
                "456": {"player_id": "456", "full_name": "Other", "position": "QB"},
            },
        )
    service._refresh(factory, 2026)
    from app.identities.models import ProviderIdentity

    with factory() as session:
        before = session.scalar(
            select(ProviderIdentity.asset_id).where(ProviderIdentity.provider == "nflverse:gsis")
        )
    with patch(
        "app.nfl.service.load_catalog",
        return_value={
            "123": {"gsis_id": "00-test"},
            "456": {"gsis_id": "00-test"},
        },
    ):
        service._refresh(factory, 2026)
    with factory() as session:
        assert (
            session.scalar(
                select(ProviderIdentity.asset_id).where(
                    ProviderIdentity.provider == "nflverse:gsis"
                )
            )
            == before
        )


def test_fullback_preserves_role_in_running_back_search(client, factory, providers):
    raw, schedule = sources()
    row = next(csv.DictReader(io.StringIO(raw.decode())))
    providers.return_value = encode([dict(row, position="FB")]), schedule
    service._refresh(factory, 2026)
    for url in ("/api/v1/nfl/players", "/api/v1/discovery/players?sport=NFL"):
        response = client.get(url, params={"position": "RB", "sport": "NFL"}).json()
        assert [p["position"] for p in response["items"]] == ["FB"]
        assert not client.get(url, params={"position": "WR"}).json()["items"]
    assert client.get("/api/v1/nfl/players/00-test/games").json()["position"] == "FB"
