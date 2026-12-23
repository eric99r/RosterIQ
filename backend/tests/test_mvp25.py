from datetime import UTC, datetime

from sqlalchemy import event, select

from app.db import get_session
from app.identities.models import ProviderIdentity
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import resolve_identity
from app.imports.models import ImportRun, RunStatus
from app.imports.service import freshness, public_freshness
from app.nfl.identity_import import enrich, exact_pairs
from app.nfl.models import NflAthlete
from app.players.models import Sport
from app.providers.sleeper import import_catalog


def test_public_history_hides_private_scopes(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        for dataset, scope in [
            ("players", "NFL"),
            ("league_rosters", "secret-team"),
            ("weekly_stats", "secret-team"),
        ]:
            session.add(
                ImportRun(
                    source="sleeper",
                    dataset=dataset,
                    scope=scope,
                    status=RunStatus.SUCCEEDED,
                    started_at=datetime.now(UTC),
                    ended_at=datetime.now(UTC),
                    fetch_mode="file",
                )
            )
        session.commit()
        private = session.scalar(select(ImportRun.id).where(ImportRun.dataset == "league_rosters"))
    for url in [
        "/api/v1/discovery/players",
        "/api/v1/discovery/players?sport=NFL",
        "/api/v1/imports/runs",
        "/api/v1/imports/runs?scope=secret-team",
    ]:
        response = client.get(url)
        assert response.status_code == 200
        assert "secret-team" not in response.text
    assert client.get(f"/api/v1/imports/runs/{private}").status_code == 404
    assert (
        client.get("/api/v1/imports/freshness?dataset=league_rosters&scope=secret-team").status_code
        == 404
    )
    assert client.get("/api/v1/imports/runs").json()["total"] == 1


def test_provider_namespace_is_reserved(client):
    for provider in ("sleeper:nfl", "nflverse:gsis", "espn:nba", "nflverse:team"):
        assert (
            client.post(
                "/api/v1/players",
                json={
                    "provider": provider,
                    "provider_player_id": "1",
                    "name": "Example",
                    "sport": "NFL",
                },
            ).status_code
            == 422
        )


def test_exact_crosswalk_is_one_to_one_and_idempotent(client):
    raw = b"gsis_id,sleeper_id\n00-0000001,123\n00-0000002,456\n00-0000003,456\n"
    assert exact_pairs(raw) == {"00-0000001": "123"}
    catalog = {"123": {"player_id": "123", "full_name": "Catalog Player", "position": "RB"}}
    with next(client.app.dependency_overrides[get_session]()) as session:
        import_catalog(session, catalog)
        identity = resolve_identity(
            session,
            IdentityInput(
                provider="nflverse:gsis",
                sport=Sport.NFL,
                provider_player_id="00-0000001",
                source_name="Other display name",
                provenance="fixture",
            ),
        )
        original = identity.id
        assert enrich(session, raw, catalog)["mapped"] == 1
        assert enrich(session, raw, catalog)["mapped"] == 0
        assert session.get(ProviderIdentity, original).asset_id is not None
        assert session.get(ProviderIdentity, original).resolution_evidence.startswith(
            "DynastyProcess"
        )
        session.commit()


def test_research_contracts_in_openapi(client):
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/v1/discovery/players",
        "/api/v1/comparison",
        "/api/v1/nba/players",
        "/api/v1/nfl/players",
        "/api/v1/trends",
        "/api/v1/nfl/defenses",
    ):
        schema = paths[path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        assert "$ref" in schema


def test_shared_catalog_lookup_reports_ambiguity(client):
    catalog = {"123": {"player_id": "123", "full_name": "Example RB", "position": "RB"}}
    with next(client.app.dependency_overrides[get_session]()) as session:
        import_catalog(session, catalog)
        seed = session.scalar(
            select(ProviderIdentity).where(ProviderIdentity.provider == "sleeper:nfl")
        )
        player_id = seed.player_id
        for key in ("00-0000001", "00-0000002"):
            identity = resolve_identity(
                session,
                IdentityInput(
                    provider="nflverse:gsis",
                    sport=Sport.NFL,
                    provider_player_id=key,
                    source_name="Example RB",
                    provenance="fixture",
                ),
                trusted_references=(
                    SourceIdentity(
                        provider="sleeper:nfl", sport=Sport.NFL, provider_player_id="123"
                    ),
                ),
            )
            session.add(NflAthlete(gsis_id=key, identity_id=identity.id, name=identity.source_name))
        session.commit()
    response = client.get(f"/api/v1/players/{player_id}/research").json()
    assert response == {"sport": "NFL", "player": None, "status": "ambiguous"}
    assert client.get(f"/api/v1/nfl/catalog/{player_id}").json() == {"gsis_id": None}


def test_batched_public_freshness_matches_single_scope(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        now = datetime.now(UTC)
        for season in ("2023", "2024", "2025", "2026"):
            session.add(
                ImportRun(
                    source="nflverse",
                    dataset="weekly_stats",
                    scope=season,
                    status=RunStatus.SUCCEEDED,
                    started_at=now,
                    ended_at=now,
                    fetch_mode="file",
                )
            )
        session.flush()
        statements = []
        connection = session.connection()

        def count(*args):
            statements.append(args[2])

        event.listen(connection, "before_cursor_execute", count)
        try:
            batch = public_freshness(session, "NFL")
        finally:
            event.remove(connection, "before_cursor_execute", count)
        assert len(statements) == 2
        assert len(batch) == 4
        for row in batch:
            single = freshness(
                session, source=row["source"], dataset=row["dataset"], scope=row["scope"]
            )
            assert row["latest_run"] == single["latest_run"]
            assert row["last_successful_run"] == single["last_successful_run"]
