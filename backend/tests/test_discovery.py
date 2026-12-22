from datetime import date

from sqlalchemy import select

from app.db import get_session
from app.identities.models import ProviderIdentity
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import resolve_identity
from app.nba.models import NbaAthlete, NbaLog
from app.players.discovery import populate_nba_catalog
from app.players.models import Player, Sport


def test_canonical_alias_search_and_unresolved_names(client):
    original = client.post(
        "/api/v1/players",
        json={
            "provider": "test",
            "provider_player_id": "one",
            "name": "Nikola Jokić",
            "sport": "NBA",
            "team": "DEN",
            "position": "C",
        },
    ).json()
    with next(client.app.dependency_overrides[get_session]()) as session:
        resolve_identity(
            session,
            IdentityInput(
                provider="other",
                sport=Sport.NBA,
                provider_player_id="001",
                source_name="N. Jokic",
                provenance="synthetic trusted crosswalk",
            ),
            trusted_references=(
                SourceIdentity(provider="test", sport=Sport.NBA, provider_player_id="one"),
            ),
        )
        resolve_identity(
            session,
            IdentityInput(
                provider="ambiguous",
                sport=Sport.NBA,
                provider_player_id="002",
                source_name="Nikola Jokić",
                provenance="synthetic name-only record",
            ),
        )
        session.commit()
    url = "/api/v1/discovery/players"
    all_rows = client.get(url + "?q=jokic").json()
    assert all_rows["total"] == 2
    resolved = client.get(url + "?q=n.jokic&resolution=resolved").json()["items"][0]
    assert resolved["canonical_id"] == original["id"]
    assert len(resolved["sources"]) == 2
    assert client.get(url + "?q=JOKIĆ&team=den&position=c").json()["total"] == 1
    assert client.get(url + "?sport=NFL").json()["total"] == 0
    assert client.get(url + "?q=%25").json()["total"] == 0
    assert client.get(url + "?resolution=unresolved").json()["items"][0]["canonical_id"] is None
    first = client.get(url + "?limit=1").json()
    second = client.get(url + "?limit=1&offset=1").json()
    assert first["total"] == second["total"] == 2
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert client.get(url + "?limit=1").json()["items"] == first["items"]
    for query in ("limit=101", "offset=-1", "sport=MLB", "sort=bad", "resolution=guess"):
        assert client.get(url + "?" + query).status_code == 422


def test_nba_catalog_replay_latest_evidence_and_missing_attributes(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        identity = resolve_identity(
            session,
            IdentityInput(
                provider="espn:nba",
                sport=Sport.NBA,
                provider_player_id="001",
                source_name="Example Guard",
                provenance="synthetic ESPN ID",
            ),
        )
        session.add(NbaAthlete(espn_id="001", identity_id=identity.id, name="Example Guard"))
        session.flush()
        for year, team in [(2023, "OLD"), (2026, "NEW")]:
            session.add(
                NbaLog(
                    espn_id="001",
                    game_id=str(year),
                    season=year,
                    season_type="REG",
                    gameday=date(year, 11, 1),
                    team=team,
                    opponent="BOS",
                    position="G-F",
                    did_not_play=False,
                    stats={"points": 20 if year == 2026 else 12},
                )
            )
        session.flush()
        assert populate_nba_catalog(session) == 1
        first_id = identity.player_id
        assert populate_nba_catalog(session) == 1
        assert identity.player_id == first_id
        assert identity.asset_id is None  # Catalog population is not canonical resolution.
        assert len(session.scalars(select(Player)).all()) == 1
        assert session.get(Player, first_id).team == "NEW"
        session.commit()
    result = client.get("/api/v1/discovery/players?position=F&team=new").json()
    assert result["total"] == 1
    entry = result["items"][0]
    assert entry["last_observed"] == "2026-11-01"
    assert entry["sources"][0]["research"] == {"player": "001", "season": 2026}
    assert entry["resolution"] == "unresolved"
    result = client.get(
        "/api/v1/discovery/players?sport=NBA&current_only=true&include_stats=true&sort=performance"
    ).json()
    assert result["total"] == 1
    summary = result["items"][0]["season_stats"]
    assert summary["logs"] == 1
    assert summary["averages"]["points"] == 20
    assert summary["averages"]["rebounds"] is None
    assert client.get("/api/v1/discovery/players?sport=NBA&ranked_only=true").json()["total"] == 0
    with next(client.app.dependency_overrides[get_session]()) as session:
        latest = session.get(NbaLog, ("001", "2026"))
        latest.team = ""
        latest.position = ""
        latest.season = 2025
        session.commit()
    missing = client.get("/api/v1/discovery/players").json()["items"][0]
    assert missing["team"] is None and missing["position"] is None
    assert client.get("/api/v1/discovery/players?sport=NBA&current_only=true").json()["total"] == 0
    with next(client.app.dependency_overrides[get_session]()) as session:
        assert session.scalar(select(ProviderIdentity)).player_id == first_id
