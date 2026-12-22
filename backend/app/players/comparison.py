"""Resolve comparison selections by stable identity and reuse historical summaries."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.core.config import get_settings
from app.core.game_research import LogFilters
from app.identities.models import AssetType, FantasyAsset, ProviderIdentity
from app.nba import service as nba
from app.nba.models import NbaAthlete
from app.nba.provider import METRICS as NBA_METRICS
from app.nba.provider import RATES as NBA_RATES
from app.nfl import defense_service as defense
from app.nfl import service as nfl
from app.nfl.aggregation import RATES as NFL_RATES
from app.nfl.aggregation import Window, aggregate
from app.nfl.defense_provider import METRICS as DEFENSE_METRICS
from app.nfl.models import DefenseUnit, NflAthlete
from app.nfl.provider import METRICS as NFL_METRICS
from app.players.models import Sport
from app.players.router import Database

router = APIRouter(prefix="/comparison", tags=["Player comparison"])


def resolve_selection(session, selection):
    prefix, _, value = selection.partition(":")
    try:
        key = UUID(value)
    except ValueError:
        raise HTTPException(422, "Invalid comparison identity") from None
    if prefix == "identity":
        identity = session.get(ProviderIdentity, key)
        if identity is None:
            raise HTTPException(404, "Comparison identity not found")
        if identity.asset_id is None:
            return identity, [identity.id], f"identity:{identity.id}", identity.source_name
        key = identity.asset_id
    elif prefix != "athlete":
        raise HTTPException(422, "Invalid comparison identity kind")
    asset = session.get(FantasyAsset, key)
    if asset is None:
        raise HTTPException(404, "Comparison asset not found")
    identities = session.scalars(
        select(ProviderIdentity.id).where(ProviderIdentity.asset_id == key)
    ).all()
    return asset, identities, f"athlete:{asset.id}", asset.name


@router.get("")
def compare(
    session: Database,
    sport: Sport,
    selection: Annotated[
        list[Annotated[str, Query(max_length=50)]], Query(min_length=1, max_length=4)
    ],
    season: Annotated[int | None, Query(ge=2023, le=2100)] = None,
    season_type: Literal["REG", "POST"] = "REG",
    asset_type: AssetType = AssetType.ATHLETE,
    date_from: date | None = None,
    date_to: date | None = None,
):
    settings = get_settings()
    current = settings.nba_season if sport == Sport.NBA else settings.nfl_season
    season = current if season is None else season
    if not (max(2023, current - 3) if sport == Sport.NBA else 2023) <= season <= current:
        raise HTTPException(422, "Season outside supported history")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Start date must not follow end date")
    if sport == Sport.NBA and asset_type == AssetType.TEAM_DEFENSE:
        raise HTTPException(422, "Team defenses are NFL assets")
    window = Window("season", date_from, date_to)
    is_defense = asset_type == AssetType.TEAM_DEFENSE
    metrics, rates = (
        (DEFENSE_METRICS, {})
        if is_defense
        else (NBA_METRICS, NBA_RATES)
        if sport == Sport.NBA
        else (NFL_METRICS, NFL_RATES)
    )
    items, seen = [], set()
    for requested in selection:
        asset, identities, canonical_key, name = resolve_selection(session, requested)
        if asset.sport != sport or asset.asset_type != asset_type:
            raise HTTPException(422, "Compare selections from the same sport and asset type")
        if canonical_key in seen:
            raise HTTPException(422, "Duplicate comparison athlete")
        seen.add(canonical_key)
        if is_defense:
            keys = (
                session.scalars(
                    select(DefenseUnit.team).where(DefenseUnit.asset_id == asset.id)
                ).all()
                if isinstance(asset, FantasyAsset)
                else []
            )
            read = defense.game_logs
        elif sport == Sport.NBA:
            keys = session.scalars(
                select(NbaAthlete.espn_id).where(NbaAthlete.identity_id.in_(identities))
            ).all()
            read = nba.game_logs
        else:
            keys = session.scalars(
                select(NflAthlete.gsis_id).where(NflAthlete.identity_id.in_(identities))
            ).all()
            read = nfl.game_logs
        result = (
            read(session, keys[0], season, season_type, window, LogFilters(limit=1))
            if len(keys) == 1
            else None
        )
        if sport == Sport.NFL and not is_defense and len(keys) == 1 and result is None:
            raise HTTPException(404, "NFL fantasy player not found")
        items.append(
            {
                "selection": requested,
                "resolved_selection": canonical_key,
                "name": name,
                "identity_status": "resolved"
                if canonical_key.startswith("athlete:")
                else "unresolved",
                "source_player_id": keys[0] if len(keys) == 1 else None,
                "reason": "ambiguous statistical identities"
                if len(keys) > 1
                else "no imported statistical identity"
                if not result
                else None,
                "summary": result["summary"]
                if result
                else aggregate([], window, metrics, rates, sport="D/ST" if is_defense else sport),
                "source_status": result["source_status"] if result else None,
            }
        )
    return {
        "sport": sport,
        "asset_type": asset_type,
        "season": season,
        "season_type": season_type,
        "date_from": date_from,
        "date_to": date_to,
        "metrics": metrics,
        "items": items,
        "calculated_at": datetime.now(UTC),
        "denominator": "explicitly played games" if sport == Sport.NBA else "recorded games",
    }
