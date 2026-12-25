from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.identities.models import AssetType, ProviderIdentity
from app.identities.schemas import IdentityInput
from app.identities.service import create_asset_for_identity, resolve_identity
from app.players.models import Sport
from app.profiles import espn_sync, roster_service
from app.profiles.models import LeagueSeason, LeagueSettingsVersion, PlatformAccount
from app.profiles.roster_models import RosterSnapshot
from app.profiles.roster_schemas import RosterImport
from app.providers.espn_league import EspnError
from app.providers.sleeper import import_catalog

ROOT = "/api/v1/profiles"


def roster_file():
    return {
        "schema_version": 1,
        "account": {"platform": "sleeper", "external_account_id": "sample"},
        "league": {
            "platform": "sleeper",
            "sport": "NFL",
            "external_league_id": "league",
            "season": 2026,
            "settings": {
                "league_size": 2,
                "scoring_format": "points",
                "scoring_weights": {"receptions": 0.5},
            },
        },
        "managed_external_team_id": "1",
        "source_as_of": (datetime.now(UTC) - timedelta(days=2)).isoformat(),
        "scope": "team",
        "complete": True,
        "teams": [
            {
                "external_team_id": "1",
                "name": "Example roster",
                "entries": [
                    {
                        "provider_player_id": "123",
                        "name": "Matched RB",
                        "slot": "RB",
                        "slot_kind": "starter",
                        "slot_index": 1,
                        "eligible_positions": ["RB"],
                        "status": "active",
                    },
                    {
                        "provider_player_id": "KC",
                        "name": "KC D/ST",
                        "asset_type": "TEAM_DEFENSE",
                        "slot": "D/ST",
                        "slot_kind": "starter",
                        "slot_index": 1,
                        "eligible_positions": ["D/ST"],
                    },
                    {
                        "provider_player_id": "missing",
                        "name": "Private unmatched player",
                        "slot": "IR",
                        "slot_kind": "injured",
                        "slot_index": 1,
                        "eligible_positions": None,
                        "status": "injured",
                    },
                ],
            }
        ],
    }


def seed(client):
    with next(client.app.dependency_overrides[get_session]()) as session:
        import_catalog(
            session, {"123": {"player_id": "123", "full_name": "Matched RB", "position": "RB"}}
        )
        defense = resolve_identity(
            session,
            IdentityInput(
                provider="sleeper:nfl",
                sport=Sport.NFL,
                provider_player_id="KC",
                source_name="KC D/ST",
                asset_type=AssetType.TEAM_DEFENSE,
                provenance="synthetic fixture",
            ),
        )
        create_asset_for_identity(session, defense.id, reason="fixture")
        session.commit()


def apply(client, data, expected=201):
    response = client.post(ROOT + "/roster-imports/apply", json=data)
    assert response.status_code == expected, response.text
    return response.json()


def test_research_context_requires_fresh_league_coverage(client, monkeypatch):
    doc = roster_file()
    doc["account"]["platform"] = doc["league"]["platform"] = "espn"
    doc["teams"][0]["entries"] = doc["teams"][0]["entries"][:1]
    doc["source_as_of"] = (datetime.now(UTC) - timedelta(minutes=2)).isoformat()
    ids = {}
    with next(client.app.dependency_overrides[get_session]()) as session:
        for external in ("123", "456", "789", "246"):
            identity = resolve_identity(
                session,
                IdentityInput(
                    provider="espn:nfl",
                    sport=Sport.NFL,
                    provider_player_id=external,
                    source_name=f"Synthetic {external}",
                    provenance="synthetic fixture",
                ),
            )
            create_asset_for_identity(session, identity.id, reason="fixture")
            ids[external] = str(identity.asset_id)
        session.commit()
    calls = []

    def provider(_session, _managed_id, status, offset):
        calls.append((status, offset))
        return {
            "items": [
                {"provider_player_id": item, "eligible_positions": ["RB", "FLEX"]}
                for item in (("123", "456", "missing") if status == "FA" else ("789",))
            ],
            "next_offset": 25 if status == "FA" else None,
            "observed_at": datetime.now(UTC),
        }

    monkeypatch.setattr(espn_sync, "read_availability", provider)
    partial = apply(client, doc)
    url = ROOT + "/managed-teams/" + partial["managed_team_id"] + "/research-context"
    reply = client.get(url, params={"availability_offset": 0})
    body = reply.json()
    assert reply.status_code == 200, reply.text
    assert reply.headers["cache-control"] == "no-store"
    assert body["coverage"] == "team_only"
    assert body["provider_status"] == "needs_snapshot"
    assert body["entries"][0]["status"] == "owned"
    assert body["entries"][0]["on_my_team"]
    assert not calls

    doc["scope"] = "league"
    doc["source_as_of"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    other = deepcopy(doc["teams"][0]["entries"][0])
    other["provider_player_id"] = "246"
    doc["teams"].append({"external_team_id": "2", "entries": [other]})
    fresh = apply(client, doc)
    assert client.get(url, params={"snapshot_id": partial["snapshot_id"]}).status_code == 409
    body = client.get(
        url, params={"availability_offset": 0, "snapshot_id": fresh["snapshot_id"]}
    ).json()
    assert body["coverage"] == "complete_league"
    assert body["provider_status"] == "checked"
    assert body["next_offset"] == 25
    items = {item["asset_id"]: item for item in body["entries"]}
    assert len(items) == 4
    assert items[ids["123"]]["status"] == "owned"
    assert not items[ids["246"]]["on_my_team"]
    assert items[ids["456"]]["status"] == "available"
    assert items[ids["456"]]["eligible_positions"] == ["RB", "FLEX"]
    assert items[ids["789"]]["status"] == "waivers"
    assert calls == [("FA", 0), ("W", 0)]

    def unavailable(*_args):
        raise EspnError("Connection unavailable", 401)

    monkeypatch.setattr(espn_sync, "read_availability", unavailable)
    body = client.get(url, params={"availability_offset": 0}).json()
    assert body["provider_status"] == "unavailable"
    assert {item["status"] for item in body["entries"]} == {"owned"}

    with next(client.app.dependency_overrides[get_session]()) as session:
        stale_at = datetime.now(UTC) - timedelta(days=2)
        for row in session.scalars(select(RosterSnapshot)):
            row.source_as_of = stale_at
        session.commit()
    body = client.get(url, params={"availability_offset": 0}).json()
    assert body["freshness"] == "stale"
    assert body["provider_status"] == "needs_snapshot"


def test_preview_private_unresolved_and_idempotent_replay(client):
    seed(client)
    document = roster_file()
    preview = client.post(ROOT + "/roster-imports/preview", json=document)
    assert preview.status_code == 200, preview.text
    assert preview.json()["entries"] == 3 and preview.json()["unresolved"] == 1
    assert preview.json()["rows"][2]["identity_id"] is None
    assert client.get(ROOT + "/managed-teams").json()["total"] == 0
    result = apply(client, document)
    url = ROOT + "/managed-teams/" + result["managed_team_id"] + "/roster"
    read = client.get(url).json()
    assert read["freshness"] == "stale" and read["ownership_coverage"] == "team_only"
    assert len(read["entries"]) == 3
    assert next(row for row in read["entries"] if row["slot"] == "IR")["identity_id"] is None
    assert next(row for row in read["entries"] if row["slot"] == "D/ST")["canonical_id"] is not None
    reordered = deepcopy(document)
    reordered["teams"][0]["entries"].reverse()
    replay = apply(client, reordered, 200)
    assert replay["replayed"] and replay["snapshot_id"] == result["snapshot_id"]
    assert client.get(url + "/snapshots").json()["total"] == 1
    assert "Private unmatched player" not in client.get("/api/v1/discovery/players").text
    with next(client.app.dependency_overrides[get_session]()) as session:
        assert session.scalar(select(func.count()).select_from(ProviderIdentity)) == 2
        import_catalog(
            session,
            {"missing": {"player_id": "missing", "full_name": "Later verified", "position": "WR"}},
        )
    assert apply(client, document, 200)["snapshot_id"] == result["snapshot_id"]
    updated = client.get(url).json()
    assert (
        next(row for row in updated["entries"] if row["slot"] == "IR")["canonical_id"] is not None
    )
    assert (
        next(row for row in updated["entries"] if row["slot"] == "IR")["asset_id_at_import"] is None
    )


def test_history_settings_and_stale_failure(client):
    seed(client)
    document = roster_file()
    first = apply(client, document)
    newer = deepcopy(document)
    newer["source_as_of"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    newer["league"]["settings"]["scoring_weights"]["receptions"] = 1
    newer["teams"][0]["entries"].pop()
    second = apply(client, newer)
    url = ROOT + "/managed-teams/" + first["managed_team_id"] + "/roster"
    assert first["snapshot_id"] != second["snapshot_id"]
    assert client.get(url).json()["settings_version"]["version"] == 2
    old = client.get(url + "/snapshots/" + first["snapshot_id"]).json()
    assert len(old["entries"]) == 3 and old["settings_version"]["version"] == 1
    outdated = deepcopy(document)
    outdated["teams"][0]["entries"].pop()
    assert client.post(ROOT + "/roster-imports/apply", json=outdated).status_code == 409
    read = client.get(url).json()
    assert read["snapshot"]["id"] == second["snapshot_id"]
    assert read["latest_attempt"]["status"] == "failed"
    assert read["freshness"] == "fresh"
    assert client.get("/api/v1/imports/runs").json()["total"] == 0


def test_league_coverage_and_account_scoped_history(client):
    document = roster_file()
    document["scope"] = "league"
    document["teams"].append({"external_team_id": "2", "name": "Other team", "entries": []})
    one = apply(client, document)
    url = ROOT + "/managed-teams/" + one["managed_team_id"] + "/roster"
    assert client.get(url).json()["snapshot"]["roster_count"] == 2
    assert client.get(url).json()["ownership_coverage"] == "complete_league"
    account = client.post(
        ROOT + "/accounts", json={"platform": "sleeper", "external_account_id": "other"}
    ).json()
    league = client.get(ROOT + "/league-seasons").json()["items"][0]
    managed = client.post(
        ROOT + "/managed-teams",
        json={
            "account_id": account["id"],
            "league_season_id": league["id"],
            "external_team_id": "1",
            "name": "Example roster",
        },
    ).json()
    empty = client.get(ROOT + "/managed-teams/" + managed["id"] + "/roster").json()
    assert empty["snapshot"] is None and empty["entries"] == [] and empty["latest_attempt"] is None
    assert (
        client.get(
            ROOT + "/managed-teams/" + managed["id"] + "/roster/snapshots/" + one["snapshot_id"]
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "change",
    [
        "partial",
        "duplicate_player",
        "duplicate_slot",
        "incomplete_league",
        "timezone",
        "bad_defense",
        "wrong_platform",
    ],
)
def test_invalid_snapshot_does_not_create_profile(client, change):
    data = roster_file()
    entries = data["teams"][0]["entries"]
    if change == "partial":
        data["complete"] = False
    elif change == "duplicate_player":
        entries.append({**entries[0], "slot_index": 2})
    elif change == "duplicate_slot":
        entries.append({**entries[0], "provider_player_id": "another"})
    elif change == "incomplete_league":
        data["scope"] = "league"
    elif change == "timezone":
        data["source_as_of"] = "2026-11-01T12:00:00"
    elif change == "bad_defense":
        data["league"]["sport"] = "NBA"
    elif change == "wrong_platform":
        data["account"]["platform"] = "espn"
    response = client.post(ROOT + "/roster-imports/apply", json=data)
    assert response.status_code == 422, response.text
    assert client.get(ROOT + "/managed-teams").json()["total"] == 0


def test_failure_rolls_back_entire_new_profile_and_snapshot(client, monkeypatch):
    data = RosterImport.model_validate(roster_file())
    original = roster_service.stage_import

    def fail(session, *args):
        original(session, *args)
        session.flush()
        raise RuntimeError("simulated error")

    monkeypatch.setattr(roster_service, "stage_import", fail)
    with next(client.app.dependency_overrides[get_session]()) as session:
        with pytest.raises(RuntimeError):
            roster_service.apply_snapshot(session, data)
        for model in (PlatformAccount, LeagueSeason, LeagueSettingsVersion, RosterSnapshot):
            assert session.scalar(select(func.count()).select_from(model)) == 0
