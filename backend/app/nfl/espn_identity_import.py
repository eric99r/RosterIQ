"""Link ESPN NFL IDs from cached public sources, independent of fantasy rosters.

Run without --apply to preview the changes. No private league or credential
is required. Existing canonical links and contradictory evidence are preserved.
"""

import argparse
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
from app.nfl.provider import rows
from app.players.models import Sport
from app.providers.espn_league import PRO_TEAMS
from app.providers.sleeper import load_catalog


def numeric_id(value):
    text_value = str(value or "").strip()
    return text_value if text_value.isascii() and text_value.isdigit() else None


def candidates(catalog, crosswalk, identities):
    by_espn = defaultdict(set)
    for sleeper_id, player in catalog.items():
        espn = numeric_id(player.get("espn_id"))
        if espn:
            by_espn[espn].add(sleeper_id)
    by_gsis = defaultdict(set)
    by_csv_espn = defaultdict(set)
    for row in rows(crosswalk, {"gsis_id", "espn_id"}):
        gsis, espn = row["gsis_id"].strip(), numeric_id(row["espn_id"])
        if gsis and espn:
            by_csv_espn[espn].add(gsis)
            by_gsis[gsis].add(espn)
    result = {}
    for espn in set(by_espn) | set(by_csv_espn):
        sleeper_ids, gsis_ids = by_espn[espn], by_csv_espn[espn]
        if len(sleeper_ids) > 1 or len(gsis_ids) > 1:
            continue
        references = []
        sleeper_id = next(iter(sleeper_ids), None)
        gsis_id = next(iter(gsis_ids), None)
        if sleeper_id:
            record = catalog[sleeper_id]
            if record.get("position") not in FANTASY_POSITIONS:
                continue
            direct_gsis = str(record.get("gsis_id") or "").strip()
            if direct_gsis and gsis_id and direct_gsis != gsis_id:
                continue
            if direct_gsis and by_gsis[direct_gsis] and by_gsis[direct_gsis] != {espn}:
                continue
            sleeper = identities.get(("sleeper:nfl", sleeper_id))
            if sleeper is not None and sleeper.asset_id is not None:
                references.append(sleeper)
        if gsis_id:
            if len(by_gsis[gsis_id]) != 1:
                continue
            gsis_identity = identities.get(("nflverse:gsis", gsis_id))
            if gsis_identity is not None and gsis_identity.asset_id is not None:
                references.append(gsis_identity)
        if (
            references
            and all(
                row.asset_type == AssetType.ATHLETE and row.provenance != "players API"
                for row in references
            )
            and len({row.asset_id for row in references}) == 1
        ):
            result[espn] = references
    return result


def enrich(session, catalog, crosswalk):
    if session.get_bind().dialect.name == "postgresql" and not session.scalar(
        text("SELECT pg_try_advisory_xact_lock(73492011)")
    ):
        raise RefreshBusy("Wait for the current NFL refresh to finish.")
    identities = {
        (row.provider, row.provider_player_id): row
        for row in session.scalars(
            select(ProviderIdentity)
            .where(
                ProviderIdentity.sport == Sport.NFL,
                ProviderIdentity.provider.in_(("sleeper:nfl", "nflverse:gsis", "espn:nfl")),
            )
            .with_for_update()
        )
    }
    pairs = candidates(catalog, crosswalk, identities)
    for code, team in PRO_TEAMS.items():
        sleeper = identities.get(("sleeper:nfl", team))
        if sleeper and sleeper.asset_id and sleeper.asset_type == AssetType.TEAM_DEFENSE:
            pairs[str(-16000 - code)] = [sleeper]
    by_asset = defaultdict(set)
    for espn, references in pairs.items():
        by_asset[references[0].asset_id].add(espn)
    for (provider, espn), identity in identities.items():
        if provider == "espn:nfl" and identity.asset_id is not None:
            by_asset[identity.asset_id].add(espn)
    counts = {"mapped": 0, "already_linked": 0, "conflicting_or_unreviewed": 0}
    for espn, references in sorted(pairs.items()):
        primary = references[0]
        existing = identities.get(("espn:nfl", espn))
        if len(by_asset[primary.asset_id]) != 1:
            counts["conflicting_or_unreviewed"] += 1
            continue
        if existing is not None:
            if existing.asset_id == primary.asset_id and existing.asset_type == primary.asset_type:
                counts["already_linked"] += 1
                continue
            if (
                existing.asset_id is not None
                or existing.asset_type != primary.asset_type
                or existing.trusted_references
                or existing.provenance == "players API"
                or existing.review_reason != "no_trusted_match"
            ):
                counts["conflicting_or_unreviewed"] += 1
                continue
        provenance = (
            "Public ESPN NFL defense ID and franchise code; verified ESPN team pool"
            if primary.asset_type == AssetType.TEAM_DEFENSE
            else "Exact ESPN ID in public Sleeper catalog and/or nflverse players CSV"
        )
        resolve_identity(
            session,
            IdentityInput(
                provider="espn:nfl",
                sport=Sport.NFL,
                provider_player_id=espn,
                source_name=primary.source_name,
                asset_type=primary.asset_type,
                provenance=provenance,
            ),
            trusted_references=tuple(
                SourceIdentity(
                    provider=row.provider,
                    sport=Sport.NFL,
                    provider_player_id=row.provider_player_id,
                )
                for row in references
            ),
        )
        counts["mapped"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit verified mappings")
    args = parser.parse_args()
    settings = get_settings()
    cache = Path(settings.sleeper_cache)
    catalog = load_catalog(cache, offline=True)
    crosswalk = cache.with_name("nflverse-players.csv").read_bytes()
    engine = build_engine(settings.database_url)
    try:
        with build_session_factory(engine)() as session:
            counts = enrich(session, catalog, crosswalk)
            if args.apply:
                session.commit()
            else:
                session.rollback()
            print("Applied" if args.apply else "Preview", counts)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
