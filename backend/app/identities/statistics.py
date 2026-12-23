"""Resolve statistical IDs independently of player display names."""

from sqlalchemy import select

from app.identities.models import AssetType, ProviderIdentity
from app.nba.models import NbaAthlete
from app.nfl.models import DefenseUnit, NflAthlete
from app.players.models import Sport


def statistical_ids(session, sport, asset_type, asset_id, identity_ids):
    if asset_type == AssetType.TEAM_DEFENSE:
        if asset_id is None:
            return []
        query = select(DefenseUnit.team).where(DefenseUnit.asset_id == asset_id)
    elif sport == Sport.NBA:
        query = select(NbaAthlete.espn_id).where(NbaAthlete.identity_id.in_(identity_ids))
    else:
        query = select(NflAthlete.gsis_id).where(NflAthlete.identity_id.in_(identity_ids))
    return list(session.scalars(query))


def unique_statistical_id(keys):
    candidates = set(keys)
    return next(iter(candidates)) if len(candidates) == 1 else None


def catalog_statistical_ids(session, identity):
    if identity.asset_id is None:
        ids = [identity.id]
    else:
        ids = session.scalars(
            select(ProviderIdentity.id).where(ProviderIdentity.asset_id == identity.asset_id)
        ).all()
    return statistical_ids(session, identity.sport, identity.asset_type, identity.asset_id, ids)


def catalog_statistical_id(session, identity):
    return unique_statistical_id(catalog_statistical_ids(session, identity))
