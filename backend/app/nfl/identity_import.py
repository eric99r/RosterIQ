"""Conservative DynastyProcess crosswalk enrichment for already imported NFL identities.

Run without --apply to preview. The source is downloaded once per invocation.
Existing canonical links and catalog records remain stable.
"""

import argparse
import hashlib
import re
from collections import defaultdict
from pathlib import Path

from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.refresh import RefreshBusy
from app.db import build_engine, build_session_factory
from app.identities.models import AssetType, ProviderIdentity
from app.identities.schemas import IdentityInput, SourceIdentity
from app.identities.service import resolve_identity
from app.nfl.positions import FANTASY_POSITIONS
from app.nfl.provider import download, load_espn_crosswalk, rows
from app.players.models import Sport
from app.providers.sleeper import load_catalog

URL = "https://raw.githubusercontent.com/dynastyprocess/data/master/files/db_playerids.csv"


def exact_pairs(raw):
    gsis_to_sleeper = defaultdict(set)
    sleeper_to_gsis = defaultdict(set)
    for row in rows(raw, {"gsis_id", "sleeper_id"}):
        gsis, sleeper = row["gsis_id"].strip(), row["sleeper_id"].strip()
        if not re.fullmatch(r"\d{2}-\d{7}", gsis) or not sleeper.isdecimal():
            continue
        gsis_to_sleeper[gsis].add(sleeper)
        sleeper_to_gsis[sleeper].add(gsis)
    return {
        gsis: next(iter(ids))
        for gsis, ids in gsis_to_sleeper.items()
        if len(ids) == 1 and len(sleeper_to_gsis[next(iter(ids))]) == 1
    }


def enrich(session, raw, catalog, espn_crosswalk=None):
    espn_crosswalk = espn_crosswalk or {}
    if session.get_bind().dialect.name == "postgresql" and not session.scalar(
        text("SELECT pg_try_advisory_xact_lock(73492011)")
    ):
        raise RefreshBusy("Wait for the current NFL refresh to finish.")
    pairs = exact_pairs(raw)
    identities = session.scalars(
        select(ProviderIdentity)
        .where(
            ProviderIdentity.sport == Sport.NFL,
            ProviderIdentity.provider.in_(("sleeper:nfl", "nflverse:gsis")),
            ProviderIdentity.asset_type == AssetType.ATHLETE,
        )
        .with_for_update()
    ).all()
    by_provider = {(row.provider, row.provider_player_id): row for row in identities}
    established = {
        row.asset_id
        for row in identities
        if row.provider == "nflverse:gsis" and row.asset_id is not None
    }
    claimed = defaultdict(set)
    for identity in identities:
        if identity.provider == "nflverse:gsis" and identity.asset_id is None:
            target = by_provider.get(("sleeper:nfl", pairs.get(identity.provider_player_id)))
            if target is not None and target.asset_id is not None:
                claimed[target.asset_id].add(identity.provider_player_id)
    counts = {"mapped": 0, "already_linked": 0, "unavailable_or_conflicting": 0}
    evidence = (
        "DynastyProcess db_playerids.csv exact GSIS/Sleeper pair; SHA256 "
        + hashlib.sha256(raw).hexdigest()
    )
    for identity in identities:
        if identity.provider != "nflverse:gsis":
            continue
        if identity.asset_id is not None:
            counts["already_linked"] += 1
            continue
        # Never override an explicitly conflicting or manually reviewed identity.
        sleeper_id = pairs.get(identity.provider_player_id)
        target = by_provider.get(("sleeper:nfl", sleeper_id))
        record = catalog.get(sleeper_id, {})
        direct = str(record.get("gsis_id") or "").strip()
        espn_gsis = espn_crosswalk.get(str(record.get("espn_id") or ""))
        if (
            identity.review_reason not in ("no_trusted_match", "unresolved_trusted_id")
            or identity.trusted_references
            or target is None
            or target.asset_id is None
            or target.asset_id in established
            or len(claimed[target.asset_id]) != 1
            or target.provenance == "players API"
            or record.get("position") not in FANTASY_POSITIONS
            or (direct and direct != identity.provider_player_id)
            or (espn_gsis and espn_gsis != identity.provider_player_id)
        ):
            counts["unavailable_or_conflicting"] += 1
            continue
        linked = resolve_identity(
            session,
            IdentityInput(
                provider=identity.provider,
                sport=Sport.NFL,
                provider_player_id=identity.provider_player_id,
                source_name=identity.source_name,
                provenance=evidence,
            ),
            trusted_references=(
                SourceIdentity(
                    provider="sleeper:nfl", sport=Sport.NFL, provider_player_id=sleeper_id
                ),
            ),
        )
        if linked.asset_id is not None:
            established.add(linked.asset_id)
            counts["mapped"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit validated mappings")
    args = parser.parse_args()
    settings = get_settings()
    raw = download(URL)
    catalog = load_catalog(Path(settings.sleeper_cache))
    espn = load_espn_crosswalk(Path(settings.sleeper_cache).with_name("nflverse-players.csv"))
    engine = build_engine(settings.database_url)
    try:
        with build_session_factory(engine)() as session:
            counts = enrich(session, raw, catalog, espn)
            if args.apply:
                session.commit()
            else:
                session.rollback()
            print("Applied" if args.apply else "Preview", counts)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
