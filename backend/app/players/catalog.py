"""Backfill NBA catalog rows from already imported box scores, without network calls."""

from app.core.config import get_settings
from app.db import build_engine, build_session_factory
from app.players.discovery import populate_nba_catalog


def main():
    engine = build_engine(get_settings().database_url)
    try:
        with build_session_factory(engine)() as session:
            count = populate_nba_catalog(session)
            session.commit()
            print(f"NBA catalog records synchronized: {count}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
