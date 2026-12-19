from datetime import date

from app.db import get_session
from app.identities.models import AssetType
from app.identities.schemas import IdentityInput
from app.identities.service import create_asset_for_identity, resolve_identity
from app.nba.models import NbaAthlete, NbaLog
from app.nfl.models import DefenseLog, DefenseUnit, NflGame
from app.players.models import Sport


def test_comparison_uses_shared_dates_and_canonical_ids(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        selections = []
        for i, count in [(1, 3), (2, 2)]:
            identity = resolve_identity(
                session,
                IdentityInput(
                    provider="espn:nba",
                    sport=Sport.NBA,
                    provider_player_id=str(i),
                    source_name=f"Example {i}",
                    provenance="synthetic",
                ),
            )
            if i == 1:
                identity = create_asset_for_identity(session, identity.id, reason="fixture")
            selections.append(
                f"athlete:{identity.asset_id}" if identity.asset_id else f"identity:{identity.id}"
            )
            session.add(
                NbaAthlete(espn_id=str(i), identity_id=identity.id, name=identity.source_name)
            )
            session.flush()
            for day in range(1, count + 1):
                session.add(
                    NbaLog(
                        espn_id=str(i),
                        game_id=str(day),
                        season=2026,
                        season_type="REG",
                        gameday=date(2026, 11, day),
                        team="BOS",
                        opponent="NY",
                        position="G",
                        did_not_play=False,
                        stats={
                            "points": 10 * i,
                            "field_goals_made": 0,
                            "field_goals_attempted": 0,
                        },
                    )
                )
        session.commit()
    url = "/api/v1/comparison?sport=NBA&season=2026&date_from=2026-11-02"
    url += "".join(f"&selection={key}" for key in selections)
    response = client.get(url)
    assert response.status_code == 200
    first, second = response.json()["items"]
    assert first["identity_status"] == "resolved"
    assert second["identity_status"] == "unresolved"
    assert first["summary"]["logs"] == 2
    assert second["summary"]["logs"] == 1
    assert first["summary"]["stats"]["points"] == second["summary"]["stats"]["points"] == 20
    assert first["summary"]["averages"]["points"] == 10
    assert second["summary"]["averages"]["points"] == 20
    assert first["summary"]["rates"]["field_goal_pct"]["value"] is None
    assert first["summary"]["stats"]["rebounds"] is None
    with next(client.app.dependency_overrides[get_session]()) as session:
        row = session.get(NbaLog, ("1", "3"))
        row.stats = {**row.stats, "points": 30}
        session.commit()
    assert client.get(url).json()["items"][0]["summary"]["averages"]["points"] == 20
    assert client.get(url + f"&selection={selections[0]}").status_code == 422
    assert client.get(url.replace("sport=NBA", "sport=NFL")).status_code == 422
    assert client.get(url + "&date_to=2026-11-01").status_code == 422


def test_team_defenses_compare_on_team_game_records(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        session.add(
            NflGame(
                game_id="fixture",
                season=2026,
                season_type="REG",
                week=1,
                gameday=date(2026, 9, 10),
                home_team="KC",
                away_team="BUF",
            )
        )
        selected = []
        for team, opponent, sacks in [("KC", "BUF", 3), ("BUF", "KC", 0)]:
            identity = resolve_identity(
                session,
                IdentityInput(
                    provider="sleeper:nfl",
                    sport=Sport.NFL,
                    provider_player_id=team,
                    asset_type=AssetType.TEAM_DEFENSE,
                    source_name=f"{team} D/ST",
                    provenance="fixture",
                ),
            )
            identity = create_asset_for_identity(session, identity.id, reason="fixture")
            selected.append(f"athlete:{identity.asset_id}")
            session.add(
                DefenseUnit(team=team, asset_id=identity.asset_id, name=identity.source_name)
            )
            session.flush()
            session.add(
                DefenseLog(
                    team=team,
                    game_id="fixture",
                    season=2026,
                    season_type="REG",
                    week=1,
                    opponent=opponent,
                    stats={"sacks": sacks},
                )
            )
        session.commit()
    url = "/api/v1/comparison?sport=NFL&asset_type=TEAM_DEFENSE"
    url += "".join(f"&selection={key}" for key in selected)
    data = client.get(url).json()
    assert [row["summary"]["stats"]["sacks"] for row in data["items"]] == [3, 0]
    assert data["items"][0]["summary"]["stats"]["fantasy_points"] is None
    assert client.get(url.replace("TEAM_DEFENSE", "ATHLETE")).status_code == 422
