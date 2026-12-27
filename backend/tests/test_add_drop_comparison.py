from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.db import get_session
from app.identities.schemas import IdentityInput
from app.identities.service import create_asset_for_identity, manually_link, resolve_identity
from app.nba.models import NbaAthlete, NbaLog
from app.nfl.models import NflAthlete, NflGame, NflLog
from app.players.models import Sport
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


def snapshot(client, *, nba, size, settings, slots, ownership="league", stale=False):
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
                "eligible_positions": [slot],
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
        from app.nba.models import NbaGame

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
    assert pct["roster_before"] == pytest.approx(100 * 81 / 102)
    assert pct["roster_after"] == pytest.approx(100 * 86 / 110)
    assert pct["roster_change"] < 0
    assert points["change"] == 10
    assert body["incoming"]["schedule"] == [
        {"date": upcoming.isoformat(), "opponent": "NYK", "season_type": "REG"}
    ]
