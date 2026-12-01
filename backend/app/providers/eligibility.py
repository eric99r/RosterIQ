"""Conservative NFL seed eligibility using explicit season and provider identifiers."""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.identities.models import FantasyAsset, ProviderIdentity
from app.players.models import Player, Sport


@dataclass(frozen=True)
class Eligibility:
    season: int
    last_seasons: dict[str, int]
    espn_to_gsis: dict[str, str] = field(default_factory=dict)

    @property
    def cutoff(self) -> int:
        return self.season - 3

    def obsolete_ids(self, payload: dict) -> set[str]:
        # Names, age, experience, and Sleeper's active flag are not activity evidence.
        obsolete = set()
        for key, row in payload.items():
            if not isinstance(row, dict) or row.get("position") == "DEF":
                continue
            gsis = str(row.get("gsis_id") or "").strip()
            espn_match = self.espn_to_gsis.get(str(row.get("espn_id") or "").strip())
            if gsis and espn_match and gsis != espn_match:
                continue  # Conflicting identifiers require review, never deletion.
            last = self.last_seasons.get(gsis or espn_match)
            if last is not None and last < self.cutoff:
                obsolete.add(key)
        return obsolete


def load_eligibility(path: Path, season: int) -> Eligibility:
    if not 2023 <= season <= 2100:
        raise ValueError("Season must be between 2023 and 2100")
    seasons = {}
    espn_ids: dict[str, set[str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"gsis_id", "last_season"}.issubset(reader.fieldnames or []):
            raise ValueError("Activity CSV requires gsis_id and last_season")
        for row in reader:
            key = (row["gsis_id"] or "").strip()
            value = (row["last_season"] or "").strip()
            if not key or not value:
                continue
            year = int(value)
            if not 1900 <= year <= season:
                raise ValueError("Activity season is outside the supported range")
            if key in seasons:
                raise ValueError("Duplicate GSIS ID in activity CSV")
            seasons[key] = year
            espn = (row.get("espn_id") or "").strip()
            if espn:
                espn_ids.setdefault(espn, set()).add(key)
    if not seasons or max(seasons.values()) != season:
        raise ValueError("Activity snapshot must cover the selected season")
    return Eligibility(
        season,
        seasons,
        {key: next(iter(ids)) for key, ids in espn_ids.items() if len(ids) == 1},
    )


def prune_seed_players(session: Session, obsolete: set[str]) -> int:
    """Delete only isolated catalog seeds. Caller owns the transaction.

    Refuse the entire cleanup if a candidate has been manually resolved or linked
    to another provider. Foreign keys also guard future historical dependencies.
    """
    count = 0
    players = session.scalars(
        select(Player).where(
            Player.provider == "sleeper:nfl",
            Player.sport == Sport.NFL,
            Player.provider_player_id.in_(obsolete),
        )
    ).all()
    for player in players:
        identity = session.scalar(
            select(ProviderIdentity).where(ProviderIdentity.player_id == player.id)
        )
        if identity is None or identity.match_method != "catalog_seed":
            raise ValueError("Cleanup candidate is not an isolated catalog seed")
        links = session.scalars(
            select(ProviderIdentity).where(ProviderIdentity.asset_id == identity.asset_id)
        ).all()
        if len(links) != 1 or identity.asset_id != player.id:
            raise ValueError("Cleanup candidate has additional identity links")
        asset = session.get(FantasyAsset, identity.asset_id)
        session.delete(identity)
        session.flush()
        session.delete(player)
        if asset is not None:
            session.delete(asset)
        session.flush()
        count += 1
    return count
