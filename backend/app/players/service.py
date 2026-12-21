from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.identities.service import IdentityConflictError, seed_catalog_identities
from app.nfl.positions import FANTASY_POSITIONS
from app.players.models import Player, Sport
from app.players.schemas import PlayerCreate


class DuplicatePlayerError(Exception):
    pass


def create_player(session: Session, data: PlayerCreate) -> Player:
    player = Player(**data.model_dump())
    session.add(player)
    try:
        session.flush()
        seed_catalog_identities(session, provenance="players API", player_ids=[player.id])
        session.commit()
    except IdentityConflictError:
        session.rollback()
        raise
    except IntegrityError as exc:
        session.rollback()
        # PostgreSQL identifies the exact constraint; don't hide unrelated database errors.
        diag = getattr(exc.orig, "diag", None)
        if getattr(diag, "constraint_name", None) == "uq_players_provider_identity":
            raise DuplicatePlayerError from exc
        # SQLite supports fast local tests using the same compound uniqueness rule.
        if (
            "UNIQUE constraint failed: players.provider, players.sport, players.provider_player_id"
            in str(exc.orig)
        ):
            raise DuplicatePlayerError from exc
        raise
    return player


def list_players(
    session: Session,
    sport: Sport | None,
    limit: int,
    offset: int,
    q: str | None = None,
    roster_status: str = "",
    fantasy_only: bool = False,
):
    filters = [Player.sport == sport] if sport else []
    fantasy_positions = (Player.sport != Sport.NFL) | Player.position.in_(FANTASY_POSITIONS)
    # The raw catalog can include unclassified records; fantasy views require a known position.
    filters.append(
        fantasy_positions if fantasy_only else fantasy_positions | Player.position.is_(None)
    )
    if q:
        # Escape SQL LIKE wildcards: user input is a literal substring.
        filters.append(Player.name.icontains(q, autoescape=True))
    if roster_status:
        rows = [
            player
            for player in session.scalars(select(Player).where(*filters).order_by(Player.id))
            if roster_status
            == (player.roster_freshness if roster_status == "stale" else player.roster_status)
        ]
        return {
            "items": rows[offset : offset + limit],
            "total": len(rows),
            "limit": limit,
            "offset": offset,
        }
    total = session.scalar(select(func.count()).select_from(Player).where(*filters))
    items = session.scalars(
        select(Player).where(*filters).order_by(Player.id).limit(limit).offset(offset)
    ).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def get_player(session: Session, player_id: UUID) -> Player | None:
    return session.get(Player, player_id)
