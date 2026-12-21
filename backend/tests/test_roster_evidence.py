from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.db import get_session
from app.players.models import Player
from app.providers.roster_status import attach_roster
from app.providers.sleeper import import_catalog, reconcile_roster


def test_roster_evidence(client):
    payload = {
        str(i): {
            "player_id": str(i),
            "full_name": f"Player {i}",
            "position": "QB",
            "status": status,
            "active": active,
            "team": team,
        }
        for i, (status, active, team) in enumerate(
            [
                ("Active", True, None),
                ("Inactive", False, None),
                ("Injured Reserve", True, None),
                ("Active", False, "KC"),
                ("Inactive", False, None),
                ("Inactive", False, None),
                ("Active", True, "KC"),
            ]
        )
    }
    now = datetime.now(UTC)
    with next(client.app.dependency_overrides[get_session]()) as session:
        import_catalog(session, payload)
        reconcile_roster(session, payload, now, now)
        attach_roster(
            session,
            [
                {
                    "season": "2026",
                    "week": "12",
                    "sleeper_id": "4",
                    "gsis_id": "a",
                    "team": "KC",
                    "status": "RET",
                },
                {
                    "season": "2026",
                    "week": "12",
                    "sleeper_id": "5",
                    "gsis_id": "b",
                    "team": "KC",
                    "status": "UFA",
                },
            ],
            payload,
            2026,
            now,
        )
        session.commit()
        ids = {p.provider_player_id: p.id for p in session.scalars(select(Player))}

    def get(i):
        return client.get(f"/api/v1/players/{ids[str(i)]}").json()

    assert get(0)["roster_status"] == get(1)["roster_status"] == "team_not_provided"
    assert get(2)["provider_status"] == "Injured Reserve"
    assert get(3)["roster_status"] == "conflicting"
    assert get(4)["roster_status"] == "retired"
    assert get(5)["roster_status"] == "free_agent"
    assert client.get("/api/v1/discovery/players?roster_status=retired").json()["total"] == 1
    current = client.get("/api/v1/discovery/players?roster_status=retired&current_only=true")
    assert current.json()["total"] == 0
    current = client.get("/api/v1/discovery/players?sport=NFL&current_only=true").json()
    assert [row["name"] for row in current["items"]] == ["Player 6"]
    assert client.get("/api/v1/players?roster_status=free_agent").json()["total"] == 1
    with next(client.app.dependency_overrides[get_session]()) as session:
        updated = {key: dict(row) for key, row in payload.items()}
        updated["0"]["team"] = "KC"
        reconcile_roster(session, updated, now - timedelta(days=2), now)
        assert session.get(Player, ids["0"]).roster_team is None
        del updated["1"]
        reconcile_roster(session, updated, now + timedelta(seconds=1), now)
        session.commit()
    assert get(0)["roster_team"] == "KC"
    assert get(1)["roster_status"] == "missing_from_source"
