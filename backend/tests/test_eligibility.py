from contextlib import contextmanager

import pytest
from sqlalchemy import func, select

from app.db import get_session
from app.identities.models import FantasyAsset, ProviderIdentity
from app.players.models import Player
from app.providers.eligibility import Eligibility, load_eligibility, prune_seed_players
from app.providers.sleeper import import_catalog


def catalog():
    return {
        key: {"player_id": key, "gsis_id": gsis, "full_name": key, "position": "QB"}
        for key, gsis in [("old", " old-gsis "), ("boundary", "recent"), ("rookie", None)]
    }


def test_season_boundary_and_unknowns():
    policy = Eligibility(2026, {"old-gsis": 2022, "recent": 2023})
    assert policy.obsolete_ids(catalog()) == {"old"}
    assert Eligibility(2027, policy.last_seasons).obsolete_ids(catalog()) == {"old", "boundary"}


def test_espn_fallback_and_conflicting_ids():
    policy = Eligibility(2026, {"old-gsis": 2022}, {"42": "old-gsis"})
    payload = {
        "fallback": {"espn_id": 42},
        "conflict": {"espn_id": 42, "gsis_id": "different"},
        "unknown": {"espn_id": 43},
    }
    assert policy.obsolete_ids(payload) == {"fallback"}


def test_duplicate_espn_id_is_not_used(tmp_path):
    path = tmp_path / "players.csv"
    path.write_text("gsis_id,last_season,espn_id\nx,2026,42\ny,2022,42\n")
    assert load_eligibility(path, 2026).espn_to_gsis == {}


def test_filter_and_cleanup_preserve_recent_ids(client):
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        import_catalog(session, catalog())
        original = session.scalar(select(Player.id).where(Player.provider_player_id == "boundary"))
        policy = Eligibility(2026, {"old-gsis": 2022, "recent": 2023})
        assert prune_seed_players(session, policy.obsolete_ids(catalog())) == 1
        result = import_catalog(session, catalog(), eligibility=policy)
        assert result["processed"] == 2
        assert result["skipped_obsolete"] == 1
        assert (
            session.scalar(select(Player.id).where(Player.provider_player_id == "boundary"))
            == original
        )
        for model in (Player, ProviderIdentity, FantasyAsset):
            assert session.scalar(select(func.count()).select_from(model)) == 2
        assert prune_seed_players(session, policy.obsolete_ids(catalog())) == 0


def test_cleanup_refuses_manually_resolved_identity(client):
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        import_catalog(session, catalog())
        identity = session.scalar(
            select(ProviderIdentity).where(ProviderIdentity.provider_player_id == "old")
        )
        identity.match_method = "manual"
        session.flush()
        with pytest.raises(ValueError, match="isolated"):
            prune_seed_players(session, {"old"})
        assert session.scalar(select(func.count()).select_from(Player)) == 3


def test_cleanup_can_be_rolled_back_with_identity_rows(client):
    with contextmanager(client.app.dependency_overrides[get_session])() as session:
        import_catalog(session, catalog())
        assert prune_seed_players(session, {"old"}) == 1
        session.rollback()
        for model in (Player, ProviderIdentity, FantasyAsset):
            assert session.scalar(select(func.count()).select_from(model)) == 3


@pytest.mark.parametrize("rows", ["x,2022", "x,2026\nx,2022", "x,2027", "x,nope"])
def test_activity_file_rejects_stale_ambiguous_or_invalid_evidence(tmp_path, rows):
    path = tmp_path / "players.csv"
    path.write_text("gsis_id,last_season\n" + rows)
    with pytest.raises(ValueError):
        load_eligibility(path, 2026)


def test_activity_file_accepts_current_coverage_and_missing_values(tmp_path):
    path = tmp_path / "players.csv"
    path.write_text("gsis_id,last_season\nx,2026\ny,2022\nz,\n")
    assert load_eligibility(path, 2026).last_seasons == {"x": 2026, "y": 2022}
