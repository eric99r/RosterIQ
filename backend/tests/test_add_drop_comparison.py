from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.db import get_session
from app.identities.schemas import IdentityInput
from app.identities.service import create_asset_for_identity, manually_link, resolve_identity
from app.nba.models import NbaAthlete, NbaGame, NbaLog
from app.nba.schedule import EASTERN
from app.nfl.models import NflAthlete, NflGame, NflLog
from app.players.models import Sport
from app.profiles.comparison import baseline, starts
from app.profiles.comparison.trades import roster_values
from app.profiles.research import service as research

DAY = date(2026, 11, 12)


def athlete(session, sport, native, key):
    provider, athlete_model, id_field = (
        ("espn:nba", NbaAthlete, "espn_id")
        if sport == Sport.NBA
        else ("nflverse:gsis", NflAthlete, "gsis_id")
    )
    payload = {
        "sport": sport,
        "provider_player_id": key,
        "source_name": f"Test athlete {key}",
        "provenance": "comparison fixture",
    }
    identity = resolve_identity(session, IdentityInput(provider=provider, **payload))
    identity = create_asset_for_identity(session, identity.id, reason="Synthetic fixture")
    platform_identity = resolve_identity(session, IdentityInput(provider=native, **payload))
    manually_link(session, platform_identity.id, identity.asset_id, reason="Synthetic fixture")
    session.add(
        athlete_model(**{id_field: key}, identity_id=identity.id, name=identity.source_name)
    )
    session.flush()
    return str(identity.asset_id)


def snapshot(
    client, *, nba, size, settings, slots, ownership="league", stale=False, eligibility=None
):
    platform = "yahoo" if nba else "espn"
    team = {
        "external_team_id": "1",
        "waiver_state": {"acquisitions": 2},
        "entries": [
            {
                "provider_player_id": key,
                "name": f"Test athlete {key}",
                "slot": slot,
                "slot_kind": kind,
                "slot_index": 1,
                "eligible_positions": (eligibility or {}).get(key, [slot]),
            }
            for key, slot, kind in slots
        ],
    }
    payload = {
        "schema_version": 1,
        "scope": ownership,
        "complete": True,
        "source_as_of": (
            datetime.now(UTC) - (timedelta(days=2) if stale else timedelta(minutes=1))
        ).isoformat(),
        "account": {"platform": platform, "external_account_id": "synthetic"},
        "league": {
            "platform": platform,
            "sport": "NBA" if nba else "NFL",
            "external_league_id": "synthetic",
            "season": 2026,
            "settings": {"league_size": size, **settings},
        },
        "managed_external_team_id": "1",
        "teams": [team]
        + (
            [{"external_team_id": str(i), "entries": []} for i in range(2, size + 1)]
            if ownership == "league"
            else []
        ),
    }
    response = client.post("/api/v1/profiles/roster-imports/apply", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_trade_roster_values_preserve_shooting_volume_with_partial_coverage():
    samples = {
        asset: (3, {"FG%": {"numerator": made, "denominator": attempts, "games_observed": 3}})
        for asset, made, attempts in (("a", 15, 30), ("b", 2, 2), ("c", 0, 0))
    }
    value, contributors = roster_values(["a", "b", "c", None], samples, {"FG%": "percent"})["FG%"]
    assert value == pytest.approx(100 * 17 / 32)
    assert contributors == 3
    assert roster_values(["a", "b", None, None], samples, {"FG%": "percent"}) == {}


@pytest.fixture
def category_league(client):
    performances = {
        1: [(10, 10), (11, 3)],
        2: [(20, 2), (8, 4)],
        3: [(12, 7), (12, 7)],
        4: [(13, 8), (13, 8)],
        5: [],
    }
    teams = []
    with next(client.app.dependency_overrides[get_session]()) as session:
        for team, stats in performances.items():
            entries = []
            for slot, (points, assists) in zip(("PG", "C"), stats, strict=False):
                key = f"trade-{team}-{slot}"
                athlete(session, Sport.NBA, "yahoo:nba", key)
                entries.append(
                    {
                        "provider_player_id": key,
                        "name": key,
                        "slot": slot,
                        "slot_kind": "starter",
                        "slot_index": 1,
                        "eligible_positions": [slot],
                    }
                )
                for game in range(3):
                    session.add(
                        NbaLog(
                            espn_id=key,
                            game_id=f"trade-{game}",
                            season=2026,
                            season_type="REG",
                            gameday=DAY - timedelta(days=game),
                            team="BOS",
                            opponent="NYK",
                            position=slot,
                            did_not_play=False,
                            stats={"points": points, "assists": assists},
                        )
                    )
            teams.append(
                {"external_team_id": str(team), "name": f"Team {team}", "entries": entries}
            )
        session.commit()
    response = client.post(
        "/api/v1/profiles/roster-imports/apply",
        json={
            "schema_version": 1,
            "scope": "league",
            "complete": True,
            "source_as_of": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
            "account": {"platform": "yahoo", "external_account_id": "demo-trade"},
            "league": {
                "platform": "yahoo",
                "sport": "NBA",
                "external_league_id": "demo-trade",
                "season": 2026,
                "settings": {
                    "league_size": 5,
                    "scoring_format": "categories",
                    "categories": [
                        {"key": "PTS", "direction": "higher"},
                        {"key": "AST", "direction": "higher"},
                    ],
                    "roster_slots": [
                        {"slot": key, "kind": "starter", "count": 1, "eligible_positions": [key]}
                        for key in ("PG", "C")
                    ],
                },
            },
            "managed_external_team_id": "1",
            "teams": teams,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_trade_suggestions_compare_both_sides_and_keep_unavailable_teams_visible(
    client, category_league
):
    saved = category_league
    root = f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/trade-suggestions"
    query = {"snapshot_id": saved["snapshot_id"], "priority": "PTS"}
    listed = client.get(root, params=query)
    assert listed.status_code == 200, listed.text
    assert listed.headers["cache-control"] == "no-store"
    partners = {team["name"]: team for team in listed.json()["partners"]}
    assert set(partners) == {"Team 2", "Team 3", "Team 4", "Team 5"}
    assert partners["Team 5"]["coverage"] == "unavailable"
    assert listed.json()["items"] == []
    response = client.get(root, params={**query, "partner_id": partners["Team 2"]["team_id"]})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["partner_priorities"] == ["AST"]
    assert data["partner_priority_source"] == "below_median"
    assert data["through_date"] == DAY.isoformat()
    assert data["total"] == 1
    assert data["blocked"] == 2
    assert data["one_sided"] == 1
    trade = data["items"][0]
    assert trade["manager"]["sends"] == "trade-1-PG"
    assert trade["manager"]["receives"] == "trade-2-PG"
    assert trade["manager"]["improved"] == ["PTS"]
    assert trade["partner"]["improved"] == ["AST"]
    assert trade["manager"]["categories"][0]["before"] == 10.5
    assert trade["manager"]["categories"][0]["after"] == 15.5
    assert trade["manager"]["categories"][0]["after_players"] == 2
    assert trade["manager"]["slot_moves"][0]["to_slot"] == "PG"
    assert trade["partner"]["categories"][1]["after"] == 7
    assert client.get(root, params={**query, "partner_id": uuid4()}).status_code == 404
    stale = client.get(root, params={**query, "snapshot_id": uuid4()})
    assert stale.status_code == 409


def test_waiver_board_uses_league_needs_or_saved_strategy_and_one_provider_page(
    client, category_league, monkeypatch
):
    calls = []
    with next(client.app.dependency_overrides[get_session]()) as session:
        for key, points, assists in (
            ("balanced", 14, 11),
            ("scorer", 24, 2),
            ("passer", 7, 13),
            ("wrong-slot", 40, 14),
        ):
            athlete(session, Sport.NBA, "yahoo:nba", key)
            for game in range(3):
                session.add(
                    NbaLog(
                        espn_id=key,
                        game_id=f"wire-{game}",
                        season=2026,
                        season_type="REG",
                        gameday=DAY - timedelta(days=game),
                        team="BOS",
                        opponent="NYK",
                        position="PG",
                        did_not_play=False,
                        stats={"points": points, "assists": assists},
                    )
                )
        session.commit()

    def listing(session, platform, managed_id, offset):
        calls.append(offset)
        return [
            (
                status,
                {
                    "items": [
                        {"provider_player_id": key, "eligible_positions": positions}
                        for key, positions in candidates
                    ],
                    "observed_at": datetime.now(UTC),
                    "next_offset": offset + 25,
                },
            )
            for status, candidates in [
                (
                    "available",
                    [
                        ("balanced", ["PG", "C"]),
                        ("passer", ["PG"]),
                        ("wrong-slot", ["SF"]),
                        ("trade-2-PG", ["PG"]),
                    ],
                ),
                ("waivers", [("scorer", ["C"])]),
            ]
        ]

    monkeypatch.setattr(research, "load_provider", listing)
    url = f"/api/v1/profiles/managed-teams/{category_league['managed_team_id']}/waiver-board"
    params = {"snapshot_id": category_league["snapshot_id"], "availability_offset": 25}
    response = client.get(url, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["status"] == "checked" and data["next_offset"] == 50
    assert data["needs"] == ["PTS", "AST"] == data["priorities"]
    assert data["priority_source"] == "below_median"
    assert data["candidates"] == 4
    assert [item["add_name"] for item in data["items"]] == ["Test athlete balanced"]
    assert data["items"][0]["improved"] == ["PTS", "AST"]
    assert data["items"][0]["categories"][0] == {
        "stat": "points",
        "added_rate": {"value": 14.0, "attempts": None},
        "dropped_rate": {"value": 11.0, "attempts": None},
    }
    assert data["through_date"] == DAY.isoformat()
    points = client.get(url, params={**params, "priority": "PTS"}).json()
    assert points["priority_source"] == "saved"
    assert points["items"][1]["availability"] == "waivers"
    assert points["items"][1]["drop_name"] == "trade-1-C"
    assert points["items"][1]["worsened"] == ["AST"]
    passing = client.get(url, params={**params, "priority": "AST"}).json()
    assert passing["items"][1]["add_name"] == "Test athlete passer"
    assert client.get(url, params={**params, "priority": "unknown"}).status_code == 422
    assert client.get(url, params={**params, "snapshot_id": uuid4()}).status_code == 409
    assert calls == [25, 25, 25]


@pytest.mark.parametrize("disabled", [False, True])
def test_waiver_board_weights_shooting_and_respects_league_limits(client, monkeypatch, disabled):
    def listing(*args):
        return [
            (
                "available",
                {
                    "items": [{"provider_player_id": "new", "eligible_positions": ["C"]}],
                    "observed_at": datetime.now(UTC),
                    "next_offset": None,
                },
            )
        ]

    monkeypatch.setattr(research, "load_provider", listing)
    with next(client.app.dependency_overrides[get_session]()) as session:
        # The new center shoots a higher individual percentage but takes too few
        # shots to offset the guard's lower percentage.
        for key, made, attempts, turnovers in [
            ("new", 1, 1, 1),
            ("old", 8, 10, 3),
            ("guard", 2, 10, 4),
        ]:
            athlete(session, Sport.NBA, "yahoo:nba", key)
            for game in range(3):
                session.add(
                    NbaLog(
                        espn_id=key,
                        game_id=f"rate-{game}",
                        season=2026,
                        season_type="REG",
                        gameday=DAY - timedelta(days=game),
                        team="BOS",
                        opponent="NYK",
                        position="PG" if key == "guard" else "C",
                        did_not_play=False,
                        stats={
                            "field_goals_made": made,
                            "field_goals_attempted": attempts,
                            "turnovers": turnovers,
                        },
                    )
                )
        session.commit()
    saved = snapshot(
        client,
        nba=True,
        size=10,
        slots=[("old", "C", "starter"), ("guard", "PG", "starter")],
        settings={
            "scoring_format": "categories",
            "scoring_modifiers": [],
            "transactions": {"details": {"disable_adds": disabled}},
            "categories": [
                {"key": "TO", "direction": "lower"},
                {"key": "FG%", "direction": "higher"},
            ],
            "roster_slots": [
                {"slot": pos, "kind": "starter", "count": 1, "eligible_positions": [pos]}
                for pos in ("PG", "C")
            ],
        },
    )
    url = f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/waiver-board"
    params = {"snapshot_id": saved["snapshot_id"]}
    data = client.get(url, params=params).json()
    assert data["priority_source"] == "all_categories"
    assert data["items"] == []
    items = client.get(url, params={**params, "priority": "TO"}).json()["items"]
    if disabled:
        assert items == []
    else:
        assert items[0]["improved"] == ["TO"]
        assert items[0]["worsened"] == ["FG%"]


def test_waiver_board_skips_stale_rosters(client, monkeypatch):
    saved = snapshot(
        client,
        nba=True,
        size=10,
        stale=True,
        slots=[],
        settings={
            "scoring_format": "categories",
            "categories": [{"key": "PTS", "direction": "higher"}],
        },
    )
    monkeypatch.setattr(research, "load_provider", lambda *args: pytest.fail("provider called"))
    response = client.get(
        f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/waiver-board",
        params={"snapshot_id": saved["snapshot_id"]},
    )
    assert response.json()["status"] == "needs_snapshot"
    assert response.json()["items"] == []


@pytest.fixture
def before_tipoff(monkeypatch):
    now = datetime(2026, 12, 28, 0, 30, tzinfo=UTC)

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(starts, "datetime", FixedClock)
    monkeypatch.setattr(baseline, "datetime", FixedClock)
    return now


def test_matchup_baseline_preserves_starter_priority_until_the_swap_date(client, before_tipoff):
    today = before_tipoff.astimezone(EASTERN).date()
    own, opponent, ids = [], [], {}
    with next(client.app.dependency_overrides[get_session]()) as session:
        for key, team, points, made, attempts, slot, rows in (
            ("drop", "BOS", 10, 2, 4, "PG", own),
            ("bench", "NYK", 20, 2, 5, "BN", own),
            ("opponent", "ORL", 15, 3, 6, "PG", opponent),
        ):
            ids[key] = athlete(session, Sport.NBA, "yahoo:nba", key)
            rows.append(
                {
                    "provider_player_id": key,
                    "name": key,
                    "slot": slot,
                    "slot_kind": "bench" if slot == "BN" else "starter",
                    "slot_index": 1,
                    "eligible_positions": ["PG"],
                }
            )
            for index in range(3):
                session.add(
                    NbaLog(
                        espn_id=key,
                        game_id=f"historical-{index}",
                        season=2026,
                        season_type="REG",
                        gameday=today - timedelta(days=index + 1),
                        team=team,
                        opponent="ATL",
                        position="PG",
                        did_not_play=False,
                        stats={
                            "points": points,
                            "field_goals_made": made,
                            "field_goals_attempted": attempts,
                        },
                    )
                )
        for day in range(3):
            for home, away in (("BOS", "NYK"), ("ORL", "ATL")):
                session.add(
                    NbaGame(
                        game_id=f"baseline-{day}-{home}",
                        season=2026,
                        season_type="REG",
                        gameday=today + timedelta(days=day),
                        starts_at=before_tipoff + timedelta(days=day, hours=1),
                        home_team=home,
                        away_team=away,
                        status="scheduled",
                        source_status="STATUS_SCHEDULED",
                    )
                )
        session.commit()

    imported = client.post(
        "/api/v1/profiles/roster-imports/apply",
        json={
            "schema_version": 1,
            "scope": "league",
            "complete": True,
            "source_as_of": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
            "account": {"platform": "yahoo", "external_account_id": "baseline"},
            "league": {
                "platform": "yahoo",
                "sport": "NBA",
                "external_league_id": "baseline",
                "season": 2026,
                "settings": {
                    "league_size": 3,
                    "scoring_format": "categories",
                    "lineup_locks": {"mode": "game_start"},
                    "categories": [
                        {"key": "PTS", "direction": "higher"},
                        {"key": "FG%", "direction": "higher"},
                        {"key": "FT%", "direction": "higher"},
                    ],
                    "roster_slots": [
                        {"slot": "PG", "kind": "starter", "count": 1, "eligible_positions": ["PG"]},
                        {"slot": "BN", "kind": "bench", "count": 1, "eligible_positions": []},
                    ],
                },
            },
            "managed_external_team_id": "1",
            "teams": [
                {"external_team_id": "1", "name": "Own Team", "entries": own},
                {"external_team_id": "2", "name": "Opponent Team", "entries": opponent},
                {"external_team_id": "3", "name": "Empty Team", "entries": []},
            ],
        },
    )
    assert imported.status_code == 201, imported.text
    saved = imported.json()
    url = f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/matchup-baseline"
    query = {"snapshot_id": saved["snapshot_id"]}
    listed = client.get(url, params=query)
    assert listed.status_code == 200, listed.text
    assert listed.headers["cache-control"] == "no-store"
    opponents = {row["name"]: row for row in listed.json()["opponents"]}
    assert opponents["Empty Team"]["roster_available"] is False
    query.update(
        opponent_id=opponents["Opponent Team"]["id"],
        date_from=today,
        date_to=today + timedelta(days=2),
    )
    keep = client.get(url, params=query)
    assert keep.status_code == 200, keep.text
    assert keep.json()["own"]["totals"]["points"] == 30
    result = client.get(
        url, params={**query, "drop_id": ids["drop"], "available_on": today + timedelta(days=2)}
    )
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["status"] == "estimated"
    assert data["from_date"] == today.isoformat()
    assert data["own"]["starts"] == data["opponent"]["starts"] == 3
    assert data["own"]["totals"] == {
        "points": 40,
        "field_goal_pct": 6,
        "field_goal_pct_attempts": 13,
    }
    assert data["opponent"]["totals"]["field_goal_pct_attempts"] == 18
    assert data["own"]["missing_categories"] == ["free_throw_pct"]
    with next(client.app.dependency_overrides[get_session]()) as session:
        session.get(NbaGame, "baseline-0-ORL").starts_at = before_tipoff
        session.commit()
    partial = client.get(url, params=query).json()
    assert partial["from_date"] == (today + timedelta(days=1)).isoformat()
    assert partial["own"]["totals"]["points"] == 20
    assert any(check["key"] == "same_day" for check in partial["checks"])
    assert client.get(url, params={**query, "opponent_id": uuid4()}).status_code == 404
    incomplete = client.get(url, params={**query, "date_to": today + timedelta(days=3)})
    assert incomplete.json()["status"] == "needs_evidence"
    assert incomplete.json()["own"] is None


def fake_listing(monkeypatch, status, position):
    calls = []

    def load(_session, _platform, _managed_id, offset):
        calls.append(offset)
        return [
            (
                status,
                {
                    "items": [{"provider_player_id": "incoming", "eligible_positions": [position]}],
                    "observed_at": datetime.now(UTC),
                    "next_offset": None,
                },
            )
        ]

    monkeypatch.setattr(research, "load_provider", load)
    return calls


def compare(client, saved, add, drop, **params):
    response = client.get(
        f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/add-drop-comparison",
        params={"snapshot_id": saved["snapshot_id"], "add_id": add, "drop_id": drop, **params},
    )
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_category_strategy_compares_recent_roster_strengths_without_provider_calls(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        for team in range(1, 5):
            for member in range(1, 3):
                key = f"player-{team}-{member}"
                athlete(session, Sport.NBA, "yahoo:nba", key)
                for game in range(3):
                    session.add(
                        NbaLog(
                            espn_id=key,
                            game_id=f"game-{game}",
                            season=2026,
                            season_type="REG",
                            gameday=DAY - timedelta(days=game),
                            team="BOS",
                            opponent="NYK",
                            position="PG",
                            did_not_play=False,
                            stats={
                                "points": team * 5,
                                "turnovers": team,
                                "field_goals_made": 1 if member == 1 else 6,
                                "field_goals_attempted": 1 if member == 1 else 10,
                            },
                        )
                    )
        session.commit()
    response = client.post(
        "/api/v1/profiles/roster-imports/apply",
        json={
            "schema_version": 1,
            "scope": "league",
            "complete": True,
            "source_as_of": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
            "account": {"platform": "yahoo", "external_account_id": "synthetic"},
            "league": {
                "platform": "yahoo",
                "sport": "NBA",
                "external_league_id": "synthetic",
                "season": 2026,
                "settings": {
                    "league_size": 4,
                    "scoring_format": "categories",
                    "categories": [
                        {"key": "PTS", "direction": "higher"},
                        {"key": "TO", "direction": "lower"},
                        {"key": "FG%", "direction": "higher"},
                        {"key": "FT%", "direction": "higher"},
                    ],
                },
            },
            "managed_external_team_id": "1",
            "teams": [
                {
                    "external_team_id": str(team),
                    "entries": [
                        {
                            "provider_player_id": f"player-{team}-{member}",
                            "name": f"Player {team}-{member}",
                            "slot": "PG",
                            "slot_kind": "starter",
                            "slot_index": member,
                            "eligible_positions": ["PG"],
                        }
                        for member in range(1, 3)
                    ],
                }
                for team in range(1, 5)
            ],
        },
    )
    assert response.status_code == 201, response.text
    saved = response.json()
    url = f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/category-strategy"
    result = client.get(url, params={"snapshot_id": saved["snapshot_id"]})
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    data = result.json()
    assert data["status"] == "analyzed"
    assert data["through_date"] == DAY.isoformat()
    categories = {row["key"]: row for row in data["categories"]}
    assert categories["PTS"]["guidance"] == "needs_support"
    assert categories["PTS"]["league_median"] == 15
    assert categories["TO"]["guidance"] == "strength"
    assert categories["TO"]["comparable_teams"] == 3
    assert categories["FG%"]["team_value"] == pytest.approx(100 * 7 / 11)
    assert categories["FG%"]["guidance"] == "competitive"
    assert categories["FT%"]["guidance"] == "insufficient"
    assert categories["FT%"]["team_value"] is None
    assert len(data["players"]) == 2
    assert all(player["games"] == 3 for player in data["players"])
    assert {player["categories"][2]["attempts"] for player in data["players"]} == {3, 30}
    assert client.get(url, params={"snapshot_id": uuid4()}).status_code == 409


def points_settings(reception, limit=None):
    return {
        "scoring_format": "points",
        "scoring_modifiers": [],
        "scoring_weights": {"receptions": reception, "receiving_yards": 0.1},
        "roster_slots": [
            {"slot": "WR", "kind": "starter", "count": 1, "eligible_positions": ["WR"]}
        ],
        "transactions": {
            "weekly_add_limit": {"maximum": None},
            "season_add_limit": {"maximum": limit},
        },
        "waivers": {"mode": "faab", "details": {"acquisitionBudget": 100}},
    }


@pytest.mark.parametrize(("size", "ppr", "gain"), [(10, 0, 2), (12, 1, 6)])
def test_nfl_comparison_uses_league_weights(client, monkeypatch, size, ppr, gain):
    calls = fake_listing(monkeypatch, "available", "WR")
    with next(client.app.dependency_overrides[get_session]()) as session:
        asset_ids = {
            key: athlete(session, Sport.NFL, "espn:nfl", key) for key in ("incoming", "outgoing")
        }
        session.add(
            NflGame(
                game_id="finished",
                season=2026,
                season_type="REG",
                week=1,
                gameday=DAY,
                home_team="KC",
                away_team="DEN",
                home_score=20,
                away_score=10,
            )
        )
        session.flush()
        for key, receptions, yards in [("incoming", 7, 80), ("outgoing", 3, 60)]:
            session.add(
                NflLog(
                    gsis_id=key,
                    game_id="finished",
                    season=2026,
                    season_type="REG",
                    week=1,
                    team="KC",
                    opponent="DEN",
                    position="WR",
                    stats={"receptions": receptions, "receiving_yards": yards},
                )
            )
        session.commit()
    saved = snapshot(
        client,
        nba=False,
        size=size,
        settings=points_settings(ppr),
        slots=[("outgoing", "WR", "starter")],
    )
    result = compare(
        client,
        saved,
        asset_ids["incoming"],
        asset_ids["outgoing"],
        availability_offset=25,
        date_from=DAY,
        date_to=DAY,
    )
    assert calls == [25]
    assert result["league_size"] == size
    assert result["points_total_change"] == gain
    assert result["points_average_change"] == gain
    assert result["incoming"]["from_date"] == result["incoming"]["through_date"] == DAY.isoformat()
    assert result["incoming_eligibility"] == ["WR"]
    assert result["drop_slot"] == "WR"
    assert all(check["state"] == "verified" for check in result["checks"])


@pytest.mark.parametrize(
    ("scope", "stale", "position", "limit", "blocking_key"),
    [
        ("team", False, "WR", None, "snapshot"),
        ("league", True, "WR", None, "snapshot"),
        ("league", False, "QB", None, "slot"),
        ("league", False, "WR", 2, "season_limit"),
    ],
)
def test_blocks_unverified_or_disallowed_moves(
    client, monkeypatch, scope, stale, position, limit, blocking_key
):
    calls = fake_listing(monkeypatch, "waivers", position)
    with next(client.app.dependency_overrides[get_session]()) as session:
        add = athlete(session, Sport.NFL, "espn:nfl", "incoming")
        drop = athlete(session, Sport.NFL, "espn:nfl", "outgoing")
        session.commit()
    saved = snapshot(
        client,
        nba=False,
        size=10,
        settings=points_settings(1, limit),
        slots=[("outgoing", "WR", "starter")],
        ownership=scope,
        stale=stale,
    )
    result = compare(client, saved, add, drop)
    assert not result["incoming"] and not result["outgoing"]
    assert result["points_total_change"] is None
    by_key = {item["key"]: item for item in result["checks"]}
    assert by_key[blocking_key]["state"] == "blocked"
    if blocking_key == "snapshot":
        assert not calls
    else:
        assert by_key["waivers"]["state"] == "review"
    unauthorized_drop = compare(client, saved, add, uuid4())
    assert any(
        item["key"] == "ownership" and item["state"] == "blocked"
        for item in unauthorized_drop["checks"]
    )


def test_nba_roster_percentage_uses_combined_attempts_and_schedule(client, monkeypatch):
    fake_listing(monkeypatch, "available", "C")
    upcoming = datetime.now(UTC).date() + timedelta(days=2)
    with next(client.app.dependency_overrides[get_session]()) as session:
        ids = {}
        for key, made, attempts, points in [
            ("incoming", 6, 10, 12),
            ("outgoing", 1, 2, 2),
            ("remaining", 80, 100, 160),
        ]:
            ids[key] = athlete(session, Sport.NBA, "yahoo:nba", key)
            session.add(
                NbaLog(
                    espn_id=key,
                    game_id="played",
                    season=2026,
                    season_type="REG",
                    gameday=DAY,
                    team="BOS",
                    opponent="NYK",
                    position="C",
                    did_not_play=False,
                    stats={
                        "field_goals_made": made,
                        "field_goals_attempted": attempts,
                        "points": points,
                    },
                )
            )
        session.add(
            NbaGame(
                game_id="upcoming",
                season=2026,
                season_type="REG",
                gameday=upcoming,
                home_team="BOS",
                away_team="NYK",
                status="scheduled",
                source_status="STATUS_SCHEDULED",
            )
        )
        session.commit()
    saved = snapshot(
        client,
        nba=True,
        size=12,
        settings={
            "scoring_format": "categories",
            "scoring_modifiers": [],
            "categories": [
                {"key": "FG%", "direction": "higher"},
                {"key": "PTS", "direction": "higher"},
            ],
            "roster_slots": [
                {"slot": "C", "kind": "starter", "count": 1, "eligible_positions": ["C"]},
                {"slot": "BN", "kind": "bench", "count": 1, "eligible_positions": []},
            ],
        },
        slots=[("outgoing", "C", "starter"), ("remaining", "BN", "bench")],
    )
    body = compare(client, saved, ids["incoming"], ids["outgoing"])
    pct, points = body["categories"]
    assert pct["gained"] == 60 and pct["lost"] == 50
    assert pct["stat"] == "field_goal_pct"
    assert pct["added_rate"] == {"value": 6, "attempts": 10}
    assert pct["dropped_rate"] == {"value": 1, "attempts": 2}
    assert pct["roster_before"] == pytest.approx(100 * 81 / 102)
    assert pct["roster_after"] == pytest.approx(100 * 86 / 110)
    assert pct["roster_change"] < 0
    assert points["change"] == 10
    assert points["added_rate"] == {"value": 12, "attempts": None}
    assert body["incoming"]["schedule"] == [
        {"date": upcoming.isoformat(), "opponent": "NYK", "season_type": "REG"}
    ]


def test_nba_start_estimates_consider_date_capacity_and_waiver_timing(
    client, monkeypatch, before_tipoff
):
    fake_listing(monkeypatch, "waivers", "C")
    today = before_tipoff.astimezone(EASTERN).date()
    with next(client.app.dependency_overrides[get_session]()) as session:
        ids = {}
        for key, team, position in (
            ("incoming", "CLE", "C"),
            ("outgoing", "BOS", "PG"),
            ("remaining_guard", "NYK", "PG"),
            ("remaining_center", "ORL", "C"),
        ):
            ids[key] = athlete(session, Sport.NBA, "yahoo:nba", key)
            session.add(
                NbaLog(
                    espn_id=key,
                    game_id="last",
                    season=2026,
                    season_type="REG",
                    gameday=today - timedelta(days=2),
                    team=team,
                    opponent="ATL",
                    position=position,
                    did_not_play=False,
                    stats={},
                )
            )
        for index, (day, home, away) in enumerate(
            (
                (0, "BOS", "NYK"),
                (0, "ORL", "CLE"),
                (0, "MIA", "PHI"),
                (1, "BOS", "NYK"),
                (2, "BOS", "ORL"),
                (2, "CLE", "ATL"),
                (3, "CLE", "MIL"),
                (4, "BOS", "NYK"),
                (4, "ORL", "CLE"),
            )
        ):
            session.add(
                NbaGame(
                    game_id=f"calendar-{index}",
                    season=2026,
                    season_type="REG",
                    gameday=today + timedelta(days=day),
                    starts_at=before_tipoff + timedelta(days=day, hours=-1 if home == "MIA" else 1),
                    home_team=home,
                    away_team=away,
                    status="scheduled",
                    source_status="STATUS_SCHEDULED",
                )
            )
        session.commit()
    saved = snapshot(
        client,
        nba=True,
        size=10,
        settings={
            "scoring_format": "categories",
            "categories": [{"key": "PTS", "direction": "higher"}],
            "lineup_locks": {"mode": "game_start"},
            "roster_slots": [
                {"slot": "PG", "kind": "starter", "count": 1, "eligible_positions": ["PG"]},
                {"slot": "C", "kind": "starter", "count": 1, "eligible_positions": ["C"]},
                {"slot": "BN", "kind": "bench", "count": 1, "eligible_positions": []},
            ],
        },
        slots=[
            ("outgoing", "PG", "starter"),
            ("remaining_guard", "BN", "bench"),
            ("remaining_center", "C", "starter"),
        ],
        eligibility={"remaining_guard": ["PG"]},
    )
    url = f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/start-estimate"
    query = {
        "snapshot_id": saved["snapshot_id"],
        "add_id": ids["incoming"],
        "drop_id": ids["outgoing"],
        "date_from": today,
        "date_to": today + timedelta(days=3),
    }
    no_waiver_date = client.get(url, params=query)
    assert no_waiver_date.status_code == 200, no_waiver_date.text
    assert no_waiver_date.json()["status"] == "needs_waiver_date"
    result = client.get(url, params={**query, "available_on": today})
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    data = result.json()
    assert (data["status"], data["pickup_starts"], data["drop_starts"]) == ("estimated", 1, 1)
    assert [(day["pickup"], day["drop"]) for day in data["days"]] == [
        ("full", "full"),
        ("off", "full"),
        ("full", "fits"),
        ("fits", "off"),
    ]
    assert data["days"][0]["date"] == today.isoformat()
    same_day = {**query, "date_to": today, "available_on": today}
    assert client.get(url, params=same_day).json()["status"] == "estimated"
    fake_listing(monkeypatch, "available", "C")
    unconfirmed = client.get(url, params={**query, "date_to": today}).json()
    assert unconfirmed["status"] == "needs_evidence"
    assert unconfirmed["pickup_starts"] is None
    with next(client.app.dependency_overrides[get_session]()) as session:
        session.get(NbaGame, "calendar-1").starts_at = None
        session.commit()
    untimed = client.get(url, params=same_day).json()
    assert untimed["status"] == "needs_evidence"
    assert untimed["pickup_starts"] is None
    delayed = client.get(url, params={**query, "available_on": today + timedelta(days=3)})
    assert delayed.json()["pickup_starts"] == 1
    assert delayed.json()["drop_starts"] == 0
    missing = client.get(
        url, params={**query, "date_to": today + timedelta(days=5), "available_on": today}
    )
    assert missing.json()["status"] == "needs_evidence"
    assert missing.json()["pickup_starts"] is None


def test_nba_replacement_ranking_changes_with_priorities_and_checks_lineup(client, monkeypatch):
    calls = []

    def listing(_session, _platform, _managed, offset):
        calls.append(offset)
        return [
            (
                status,
                {
                    "items": [
                        {"provider_player_id": key, "eligible_positions": [position]}
                        for key, position in players
                    ],
                    "observed_at": datetime.now(UTC),
                    "next_offset": None,
                },
            )
            for status, players in [
                ("available", [("guard", "PG"), ("ineligible", "SF"), ("unknown", "PG")]),
                ("waivers", [("center", "C")]),
            ]
        ]

    monkeypatch.setattr(research, "load_provider", listing)
    with next(client.app.dependency_overrides[get_session]()) as session:
        ids = {}
        for key, points, turnovers, made, attempts in (
            ("outgoing", 12, 4, 5, 10),
            ("utility_guard", 8, 2, 2, 5),
            ("center", 8, 1, 4, 5),
            ("guard", 19, 6, 7, 15),
            ("ineligible", 30, 0, 12, 14),
            ("unknown", None, None, None, None),
        ):
            ids[key] = athlete(session, Sport.NBA, "yahoo:nba", key)
            if points is None:
                continue
            session.add(
                NbaLog(
                    espn_id=key,
                    game_id="played",
                    season=2026,
                    season_type="REG",
                    gameday=DAY,
                    team="BOS",
                    opponent="NYK",
                    position="C" if key == "center" else "PG",
                    did_not_play=False,
                    stats={
                        "points": points,
                        "turnovers": turnovers,
                        "field_goals_made": made,
                        "field_goals_attempted": attempts,
                    },
                )
            )
        session.commit()
    saved = snapshot(
        client,
        nba=True,
        size=10,
        settings={
            "scoring_format": "categories",
            "scoring_modifiers": [],
            "categories": [
                {"key": "PTS", "direction": "higher"},
                {"key": "TO", "direction": "lower"},
                {"key": "FG%", "direction": "higher"},
            ],
            "roster_slots": [
                {"slot": "PG", "kind": "starter", "count": 1, "eligible_positions": ["PG"]},
                {"slot": "Util", "kind": "starter", "count": 1, "eligible_positions": ["PG", "C"]},
            ],
        },
        slots=[("outgoing", "PG", "starter"), ("utility_guard", "Util", "starter")],
        eligibility={"utility_guard": ["PG", "Util"]},
    )
    url = f"/api/v1/profiles/managed-teams/{saved['managed_team_id']}/replacement-rankings"
    query = {"snapshot_id": saved["snapshot_id"], "drop_id": ids["outgoing"]}
    result = client.get(url, params={**query, "priority": ["TO", "FG%"]})
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    items = result.json()["items"]
    center, guard = items[:2]
    assert center["asset_id"] == ids["center"] and center["rank"] == 1
    assert center["improved"] == ["TO", "FG%"]
    assert center["availability"] == "waivers"
    assert center["categories"][2]["roster_before"] == pytest.approx(100 * 7 / 15)
    assert center["categories"][2]["roster_after"] == 60
    expected_moves = [
        {"player": "Test athlete utility_guard", "from_slot": "Util", "to_slot": "PG"},
        {"player": "Test athlete center", "from_slot": None, "to_slot": "Util"},
    ]
    assert center["slot_moves"] == expected_moves
    assert guard["worsened"] == ["TO", "FG%"]
    by_id = {item["asset_id"]: item for item in items}
    assert by_id[ids["ineligible"]]["rank"] is None
    assert by_id[ids["ineligible"]]["checks"][0]["state"] == "blocked"
    assert by_id[ids["unknown"]]["rank"] is None
    assert by_id[ids["unknown"]]["unknown"] == ["TO", "FG%"]
    scoring = client.get(url, params={**query, "priority": "PTS"})
    assert scoring.json()["items"][0]["asset_id"] == ids["guard"]
    assert calls == [0, 0]
    assert compare(client, saved, ids["center"], ids["outgoing"])["slot_moves"] == expected_moves
