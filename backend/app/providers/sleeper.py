"""Sleeper NFL catalog adapter and transactional import."""

import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.identities.service import seed_catalog_identities
from app.players.models import Player, Sport
from app.players.schemas import PlayerCreate
from app.providers.eligibility import Eligibility

URL = "https://api.sleeper.app/v1/players/nfl"
MAX_BYTES = 50 * 1024 * 1024


class CatalogError(ValueError):
    """The catalog cannot safely be imported."""


def parse_catalog(payload: object) -> tuple[list[PlayerCreate], int]:
    if not isinstance(payload, dict) or not payload:
        raise CatalogError("Expected a nonempty Sleeper player map")
    players = []
    skipped = 0
    for provider_id, row in payload.items():
        if not isinstance(row, dict):
            raise CatalogError(f"Invalid record for {provider_id}")
        # Sleeper also includes team defenses; they are not individual players.
        if row.get("position") == "DEF":
            skipped += 1
            continue
        if row.get("sport", "nfl") != "nfl":
            raise CatalogError(f"Unexpected sport for {provider_id}")
        if row.get("player_id") != provider_id:
            raise CatalogError(f"Player ID does not match catalog key {provider_id}")
        name = row.get("full_name")
        if not name:
            name = " ".join(
                value
                for value in (row.get("first_name"), row.get("last_name"))
                if isinstance(value, str) and value.strip()
            )
        try:
            players.append(
                PlayerCreate(
                    provider="sleeper:nfl",
                    provider_player_id=provider_id,
                    name=name,
                    sport=Sport.NFL,
                    team=row.get("team") or None,
                    position=row.get("position") or None,
                )
            )
        except ValidationError as exc:
            raise CatalogError(f"Invalid player fields for {provider_id}") from exc
    if not players:
        raise CatalogError("Catalog contains no individual players")
    return players, skipped


@dataclass(frozen=True)
class CatalogSnapshot:
    payload: object
    mode: str
    fetched_at: datetime | None
    snapshot_at: datetime
    sha256: str


def load_catalog(path: Path, *, offline: bool = False, _with_metadata: bool = False) -> object:
    """Reuse the snapshot for 24 hours; never retry a provider request automatically."""
    if offline or (path.exists() and time.time() - path.stat().st_mtime < 86400):
        if path.stat().st_size > MAX_BYTES:
            raise CatalogError("Catalog exceeds 50 MiB")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not _with_metadata:
            return payload
        return snapshot(payload, "file" if offline else "cache", path)
    with urlopen(URL, timeout=30) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise CatalogError("Catalog exceeds 50 MiB")
    payload = json.loads(raw)
    parse_catalog(payload)  # Do not overwrite a usable cache with invalid provider data.
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_bytes(raw)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return snapshot(payload, "network", path) if _with_metadata else payload


def snapshot(payload: object, mode: str, path: Path) -> CatalogSnapshot:
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return CatalogSnapshot(
        payload=payload,
        mode=mode,
        fetched_at=datetime.now(UTC) if mode == "network" else None,
        snapshot_at=datetime.fromtimestamp(path.stat().st_mtime, UTC),
        sha256=digest,
    )


def load_snapshot(path: Path, *, offline: bool = False) -> CatalogSnapshot:
    return load_catalog(path, offline=offline, _with_metadata=True)


def import_catalog(
    session: Session,
    payload: object,
    *,
    commit: bool = True,
    eligibility: Eligibility | None = None,
) -> dict[str, int]:
    players, skipped = parse_catalog(payload)
    obsolete = eligibility.obsolete_ids(payload) if eligibility else set()
    players = [player for player in players if player.provider_player_id not in obsolete]
    dialect = session.get_bind().dialect.name
    insert = {"postgresql": pg_insert, "sqlite": sqlite_insert}.get(dialect)
    if insert is None:
        raise CatalogError(f"Unsupported database dialect: {dialect}")
    try:
        # Detect corrupted/manual cross-sport identities before applying any updates.
        mismatch = session.scalar(
            select(Player.id)
            .where(Player.provider == "sleeper:nfl", Player.sport != Sport.NFL)
            .limit(1)
        )
        if mismatch is not None:
            raise CatalogError("Existing sleeper:nfl identity has the wrong sport")
        for start in range(0, len(players), 500):
            statement = insert(Player).values(
                [player.model_dump() for player in players[start : start + 500]]
            )
            statement = statement.on_conflict_do_update(
                index_elements=[Player.provider, Player.sport, Player.provider_player_id],
                set_={
                    field: getattr(statement.excluded, field)
                    for field in ("name", "team", "position")
                },
            )
            player_ids = session.scalars(statement.returning(Player.id)).all()
            seed_catalog_identities(
                session, provenance="Sleeper NFL catalog", player_ids=player_ids
            )
        if commit:
            session.commit()
    except Exception:
        session.rollback()
        raise
    result = {"processed": len(players), "skipped_defenses": skipped}
    if eligibility is not None:
        result["skipped_obsolete"] = len(obsolete)
    return result


def reconcile_roster(session, payload, fetched_at, observed_at):
    """Attach exact source-ID evidence to existing catalog records.

    A replay with unknown or older fetch time cannot replace dated evidence.
    Missing records retain their last evidence and receive a missing flag.
    """
    from app.imports.service import utc

    updated = 0
    for player in session.scalars(
        select(Player).where(Player.provider == "sleeper:nfl", Player.sport == Sport.NFL)
    ):
        if player.roster_fetched_at and (
            not fetched_at or utc(fetched_at) < utc(player.roster_fetched_at)
        ):
            if player.roster_present:
                player.team = player.roster_team
            continue
        row = payload.get(player.provider_player_id)
        player.roster_observed_at = observed_at
        player.roster_fetched_at = fetched_at
        player.roster_present = row is not None
        updated += 1
        if row is None:
            player.roster_team = None
            player.provider_status = None
            player.provider_active = None
            continue
        player.roster_team = row.get("team") or None
        player.team = player.roster_team
        raw_status = row.get("status")
        player.provider_status = raw_status if isinstance(raw_status, str) else None
        active = row.get("active")
        player.provider_active = active if isinstance(active, bool) else None
    session.flush()
    return updated
