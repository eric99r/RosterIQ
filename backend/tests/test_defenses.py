from contextlib import contextmanager

import pytest

from app.db import get_session
from app.nfl import defense_provider as provider
from app.nfl import defense_service as service


def test_team_refresh_and_recovery(client, monkeypatch):
    factory = contextmanager(client.app.dependency_overrides[get_session])
    catalog = {t: dict(position="DEF", team=t, player_id=t, full_name=t) for t in provider.TEAMS}
    monkeypatch.setattr(service, "load_catalog", lambda path: catalog)
    schedule = (
        b"game_id,season,game_type,week,gameday,home_team,away_team,home_score,away_score\n"
        b"g,2026,REG,1,2026-09-10,LA,KC,0,14\n"
        b"h,2026,REG,3,2026-09-24,LA,KC,3,10\n"
    )
    header = "season,season_type,week,team,opponent_team,game_id," + ",".join(
        provider.FIELDS.values()
    )
    data = [header]
    for week, game in [(1, "g"), (3, "h")]:
        for team, opp in [("LA", "KC"), ("KC", "LA")]:
            data.append(f"2026,REG,{week},{team},{opp},{game},2,0,,0,0,0,0,0,0")
    monkeypatch.setattr(provider, "fetch", lambda season: ("\n".join(data).encode(), schedule))
    service._refresh(factory, 2026)
    url = "/api/v1/nfl/defenses/LA/games"
    original = client.get(url).json()
    assert original["total"] == 2
    assert original["summary"]["stats"]["defensive_tds"] is None
    assert original["summary"]["stats"]["interceptions"] == 0
    assert original["summary"]["stats"]["fantasy_points_allowed"] is None
    assert [row["week"] for row in original["items"]] == [3, 1]
    data[1] = data[1].replace(",g,2,", ",g,4,")
    service._refresh(factory, 2026)
    corrected = client.get(url.replace("LA", "LAR") + "?limit=1").json()
    assert corrected["asset_id"] == original["asset_id"]
    assert corrected["summary"]["stats"]["sacks"] == 6
    page = client.get(
        "/api/v1/nfl/defenses?basis=averages&limit=1&sort=sacks&direction=desc"
    ).json()
    assert page["total"] == 32
    assert len(page["items"]) == 1
    assert page["items"][0]["team"] == "LAR"
    assert page["items"][0]["averages"]["sacks"] == 3
    next_page = client.get("/api/v1/nfl/defenses?limit=1&offset=1&sort=sacks").json()
    assert next_page["items"][0]["team"] == "KC"
    assert client.get("/api/v1/discovery/players?asset_type=TEAM_DEFENSE").json()["total"] == 32
    discovered = client.get(
        "/api/v1/discovery/players?sport=NFL&asset_type=TEAM_DEFENSE&position=D/ST"
        "&current_only=true&include_stats=true&sort=performance&direction=desc&limit=1"
    ).json()
    assert discovered["total"] == 32
    assert discovered["items"][0]["team"] == "LAR"
    assert discovered["items"][0]["season_stats"]["averages"]["sacks"] == 3
    assert client.get("/api/v1/players").json()["total"] == 0
    for broken in [data + [data[1]], data[:-1], data[:-2]]:
        monkeypatch.setattr(
            provider, "fetch", lambda season, rows=broken: ("\n".join(rows).encode(), schedule)
        )
        with pytest.raises(service.RefreshFailed):
            service._refresh(factory, 2026)
        assert client.get(url).json()["summary"]["stats"]["sacks"] == 6
    assert client.get("/api/v1/nfl/defenses?season=2022").status_code == 422


def test_bye_requires_complete_regular_schedule():
    weeks = [week for week in range(1, 19) if week != 8]
    assert service.bye_week(weeks) == 8
    assert service.bye_week(weeks[:-1]) is None
    assert service.bye_week(weeks[:-1] + [1]) is None
