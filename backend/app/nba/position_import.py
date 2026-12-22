"""Populate eligibility for existing box scores without refreshing or replacing game logs."""

from sqlalchemy import select

from app.core.config import get_settings
from app.db import build_engine, build_session_factory
from app.nba.models import NbaLog
from app.nba.positions import fetch_positions, save_positions
from app.nba.service import seasons
from app.players.discovery import populate_nba_catalog


def main():
    engine = build_engine(get_settings().database_url)
    factory = build_session_factory(engine)
    try:
        for season in seasons():
            with factory() as session:
                players = set(
                    session.scalars(
                        select(NbaLog.espn_id).where(NbaLog.season == season).distinct()
                    )
                )
            if not players:
                continue
            positions = fetch_positions(season)
            if not positions:
                raise RuntimeError(
                    f"Position feed unavailable for {season}. Previous data retained."
                )
            with factory.begin() as session:
                count = save_positions(session, season, players, positions)
                populate_nba_catalog(session)
            print(f"{season}: {count}/{len(players)} athletes with specific ESPN slots")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
